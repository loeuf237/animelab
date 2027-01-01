"""Regression & contract tests for Phase 1 `animelab.errors`, `animelab.i18n`, and `structlog`."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from fastapi import FastAPI
import httpx
import pytest

from animelab.errors import APIProblem as LegacyAPIProblem, MESSAGES as LEGACY_MESSAGES
from animelab.desktop.launcher_i18n import TEXT as LAUNCHER_TEXT, language as launcher_language
from animelab.core.diagnostics import bind_log_context, clear_log_context, get_logger, install_logging, remember_secret
from animelab.errors import (
    APIOnlyExtensionError,
    APIProblem,
    AnimeLabError,
    CatalogueError,
    ConflictError,
    ErrorContractMiddleware,
    ErrorMapper,
    ExtensionError,
    InvalidSelector,
    MediaError,
    MediaInterrupted,
    NetworkError,
    NotFoundError,
    OutputError,
    PasswordBusy,
    ProtectionError,
    ProviderError,
    RateLimitError,
    RateLimited,
    RecipeVersionError,
    ResumeMismatch,
    SeanimeRuntimeError,
    SeanimeSyntaxError,
    SelectorMismatch,
    SourceNetworkError,
    StoragePermissionError,
    SubtitleError,
    UnsupportedMedia,
    ValidationError,
    VerificationRequired,
    install_error_handlers,
)
from animelab.i18n import (
    SUPPORTED_LANGUAGES,
    JsonTranslationCatalog,
    MissingTranslationKeyError,
    TranslationCatalog,
    Translator,
    locale_context,
    t,
    translator,
)
from animelab.services.extensions.aniyomi.dex_parser import RecipeVersionError as LegacyRecipeVersionError
from animelab.errors import SubtitleError as LegacySubtitleError
from animelab.services.downloads.resume import ResumeMismatch as LegacyResumeMismatch
from animelab.services.extensions.observability import (
    APIOnlyExtensionError as LegacyAPIOnlyExtensionError,
    HEALTH_MESSAGES,
    InvalidSelector as LegacyInvalidSelector,
    SelectorMismatch as LegacySelectorMismatch,
)
from animelab.services.media.contracts import UnsupportedMedia as LegacyUnsupportedMedia
from animelab.services.media.execution import MediaInterrupted as LegacyMediaInterrupted
from animelab.services.media.output_processor import OutputError as LegacyOutputError
from animelab.services.extensions.seanime.runtime import (
    SeanimeRuntimeError as LegacySeanimeRuntimeError,
    SeanimeSyntaxError as LegacySeanimeSyntaxError,
)
from animelab.services.sources.catalogue import CatalogueError as LegacyCatalogueError
from animelab.services.network.http import (
    RateLimited as LegacyRateLimited,
    SourceNetworkError as LegacySourceNetworkError,
    VerificationRequired as LegacyVerificationRequired,
)
from animelab.services.subtitles.provider import ProviderError as LegacyProviderError
from animelab.shared.accounts import PasswordBusy as LegacyPasswordBusy


def test_unified_exception_hierarchy_and_legacy_identities() -> None:
    resp_429 = httpx.Response(429, request=httpx.Request("GET", "https://source.example/ep"))
    cases: list[tuple[Exception, type[Exception], type[Exception]]] = [
        (APIProblem("mux_failed", status=422, category="media"), LegacyAPIProblem, RuntimeError),
        (VerificationRequired("https://source.example/a"), LegacyVerificationRequired, RuntimeError),
        (SourceNetworkError("private dns", "dns", "https://source.example"), LegacySourceNetworkError, httpx.ConnectError),
        (RateLimited(resp_429, 9.0), LegacyRateLimited, httpx.HTTPStatusError),
        (SubtitleError("bad vtt", refresh_required=True), LegacySubtitleError, ValueError),
        (OutputError("mux fail"), LegacyOutputError, SubtitleError),
        (UnsupportedMedia("no codec"), LegacyUnsupportedMedia, ValueError),
        (MediaInterrupted("cancelled"), LegacyMediaInterrupted, RuntimeError),
        (ResumeMismatch("etag changed"), LegacyResumeMismatch, ConnectionError),
        (CatalogueError("bad filter"), LegacyCatalogueError, ValueError),
        (SelectorMismatch("missing node"), LegacySelectorMismatch, ValueError),
        (InvalidSelector("bad css"), LegacyInvalidSelector, ValueError),
        (APIOnlyExtensionError("apk only"), LegacyAPIOnlyExtensionError, NotImplementedError),
        (SeanimeRuntimeError("v8 fail", logs=["l1"], stack="st"), LegacySeanimeRuntimeError, RuntimeError),
        (SeanimeSyntaxError("ts error"), LegacySeanimeSyntaxError, SeanimeRuntimeError),
        (ProviderError("timeout", code="prov", status=503, retry_after=4), LegacyProviderError, ValueError),
        (RecipeVersionError("v99"), LegacyRecipeVersionError, ValueError),
        (PasswordBusy("busy"), LegacyPasswordBusy, Exception),
    ]
    assert len(cases) == 18
    for exc, canonical_or_legacy, std_base in cases:
        assert isinstance(exc, AnimeLabError)
        assert isinstance(exc, canonical_or_legacy)
        assert isinstance(exc, std_base)

    # Semantic classes and ErrorMapper protocol are also available
    assert isinstance(NetworkError(), AnimeLabError)
    assert isinstance(ProtectionError(), AnimeLabError)
    assert isinstance(RateLimitError(), AnimeLabError)
    assert isinstance(MediaError(), AnimeLabError)
    assert isinstance(ExtensionError(), AnimeLabError)
    assert isinstance(StoragePermissionError(), PermissionError)
    assert isinstance(ValidationError(), ValueError)
    assert isinstance(ConflictError(), AnimeLabError)
    assert isinstance(NotFoundError(), AnimeLabError)

    class _Mapper:
        def map_error(self, exc: BaseException) -> AnimeLabError | None:
            return ValidationError(str(exc)) if isinstance(exc, ValueError) else None

    assert isinstance(_Mapper(), ErrorMapper)


@pytest.mark.asyncio
async def test_problem_i18n_and_trace_id_propagation_without_leaks() -> None:
    app = FastAPI()
    install_error_handlers(app)
    app.add_middleware(ErrorContractMiddleware)

    @app.get("/api/perm")
    async def perm() -> None:
        raise PermissionError("secret/private/path")

    @app.get("/api/verify")
    async def verify() -> None:
        raise VerificationRequired("https://private.example/challenge?token=secret-123")

    @app.get("/api/boom")
    async def boom() -> None:
        raise RuntimeError("private internal crash")

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        res_fr = await client.get("/api/perm", headers={"X-Request-ID": "trace-abc-1"})
        assert res_fr.status_code == 403
        assert res_fr.headers["x-request-id"] == "trace-abc-1"
        body_fr = res_fr.json()
        assert body_fr["problem"]["i18nKey"] == "errors.category.permission"
        assert body_fr["problem"]["messageKey"] == LEGACY_MESSAGES["permission"]
        assert body_fr["problem"]["traceId"] == "trace-abc-1"
        assert "private" not in res_fr.text

        res_en = await client.get("/api/perm", headers={"Accept-Language": "en-US,en;q=0.9"})
        assert res_en.status_code == 403
        body_en = res_en.json()
        assert body_en["problem"]["i18nKey"] == "errors.category.permission"
        assert body_en["problem"]["messageKey"] == "Access denied: this action is not allowed."
        assert body_en["problem"]["traceId"]
        assert res_en.headers["x-request-id"] == body_en["problem"]["traceId"]

        res_verif = await client.get("/api/verify", headers={"Accept-Language": "en"})
        assert res_verif.status_code == 409
        body_verif = res_verif.json()
        assert body_verif["error"] == "Verification required for private.example"
        assert body_verif["problem"]["i18nKey"] == "errors.code.verification_required"
        assert body_verif["problem"]["params"] == {"domain": "private.example"}

        res_boom = await client.get("/api/boom", headers={"Accept-Language": "en"})
        assert res_boom.status_code == 500
        assert "private" not in res_boom.text
        assert res_boom.json()["problem"]["i18nKey"] == "errors.category.internal"


def test_translator_protocol_strict_plurals_and_parity(tmp_path: Path) -> None:
    assert isinstance(translator, Translator)
    assert isinstance(translator, TranslationCatalog)
    assert translator.parity_errors() == []

    # Health messages and desktop strings come directly from shared JSON namespaces
    assert set(LAUNCHER_TEXT) == set(SUPPORTED_LANGUAGES)
    for lang in SUPPORTED_LANGUAGES:
        assert launcher_language(lang) == lang
    assert translator.t("ui.working_2", "fr") == "En cours…"
    assert translator.t("ui.working_2", "en") == "Working…"
    fr_desktop = json.loads(Path("animelab/locales/fr/desktop.json").read_text(encoding="utf-8"))
    en_desktop = json.loads(Path("animelab/locales/en/desktop.json").read_text(encoding="utf-8"))
    assert LAUNCHER_TEXT["fr"] == fr_desktop
    assert LAUNCHER_TEXT["en"] == en_desktop
    assert HEALTH_MESSAGES["healthy"] == translator.t("errors.health.healthy", lang="fr")

    # Dot notation & legacy underscore lookup & locale_context
    with locale_context("en"):
        assert t("nav.home") == "Feed"
        assert t("nav_home") == "Feed"
        assert t("errors.category.network") == "Connection to the site failed. Please try again."

    with pytest.raises(MissingTranslationKeyError):
        translator.t("does.not.exist.anywhere", strict=True)

    # Pluralization support (French 0/1 singular vs English 1 singular)
    for lang, items in (
        ("fr", {"items": {"zero": "aucun", "one": "{count} élément", "other": "{count} éléments"}}),
        ("en", {"items": {"zero": "none", "one": "{count} item", "other": "{count} items"}}),
    ):
        (tmp_path / lang).mkdir()
        (tmp_path / lang / "common.json").write_text(json.dumps(items), encoding="utf-8")
        (tmp_path / lang / "plurals.json").write_text(
            json.dumps({"ep": {"one": "{count} ép", "other": "{count} éps"}}),
            encoding="utf-8",
        )
    cat = JsonTranslationCatalog(locales_dir=tmp_path)
    assert cat.t("items", "fr", count=0) == "aucun"
    assert cat.t("plurals.ep", "fr", count=0) == "0 ép"
    assert cat.t("plurals.ep", "en", count=0) == "0 éps"
    assert cat.t("plurals.ep", "en", count=1) == "1 ép"
    assert cat.t("plurals.ep", "en", count=3) == "3 éps"


def test_cldr_plurals_fallback_chain_and_community_partial_parity(tmp_path: Path) -> None:
    assert translator.parity_errors(strict_all=True) == []

    sample = {
        "fr": {"items": {"one": "{count} fr_one", "other": "{count} fr_other"}, "only_en": "Repli français"},
        "en": {"items": {"one": "{count} en_one", "other": "{count} en_other"}, "only_en": "English fallback"},
        "ru": {"items": {"one": "{count} ru_one", "few": "{count} ru_few", "many": "{count} ru_many", "other": "{count} ru_other"}},
        "ar": {"items": {"zero": "ar_zero", "one": "ar_one", "two": "ar_two", "few": "{count} ar_few", "many": "{count} ar_many", "other": "{count} ar_other"}},
        "ja": {"items": {"other": "{count} ja_other"}},
        "es": {"items": {"one": "{count} es_one", "other": "{count} es_other"}},
    }
    for lang, data in sample.items():
        (tmp_path / lang).mkdir()
        (tmp_path / lang / "common.json").write_text(json.dumps(data), encoding="utf-8")

    cat = JsonTranslationCatalog(
        locales_dir=tmp_path,
        supported_languages=tuple(sample.keys()),
        default_language="fr",
        source_language="en",
    )
    # Community language `es` missing `only_en` falls back to `en` and stays valid in non-strict parity
    assert cat.t("only_en", "es") == "English fallback"
    assert cat.parity_errors(strict_all=False) == []
    assert any("only_en" in err for err in cat.parity_errors(strict_all=True))

    # CLDR plural rules for ru, ar, ja
    assert cat.t("items", "ru", count=1) == "1 ru_one"
    assert cat.t("items", "ru", count=2) == "2 ru_few"
    assert cat.t("items", "ru", count=5) == "5 ru_many"
    assert cat.t("items", "ar", count=0) == "ar_zero"
    assert cat.t("items", "ar", count=2) == "ar_two"
    assert cat.t("items", "ar", count=5) == "5 ar_few"
    assert cat.t("items", "ar", count=15) == "15 ar_many"
    assert cat.t("items", "ar", count=100) == "100 ar_other"
    assert cat.t("items", "ja", count=1) == "1 ja_other"


def test_structlog_redaction_via_install_logging(caplog: pytest.LogCaptureFixture) -> None:
    remember_secret("top-secret-bearer-token")
    previous = logging.getLogRecordFactory()
    install_logging()
    try:
        clear_log_context()
        bind_log_context(
            trace_id="trace-xyz",
            url="https://user:pass@secret.example/x?token=top-secret-bearer-token",
        )
        log = get_logger("animelab.test.structlog")
        with caplog.at_level(logging.INFO, logger="animelab.test.structlog"):
            log.info("struct_event", detail="top-secret-bearer-token")
        assert "trace-xyz" in caplog.text
        assert "top-secret-bearer-token" not in caplog.text
        assert "secret.example" in caplog.text

        caplog.clear()
        with caplog.at_level(logging.INFO, logger="animelab.test.structlog"):
            log.info("cred_dump", secret="top-secret-bearer-token")
        assert "[redacted sensitive log]" in caplog.text
        assert "top-secret-bearer-token" not in caplog.text
    finally:
        clear_log_context()
        logging.setLogRecordFactory(previous)
