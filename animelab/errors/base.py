"""Dedicated domain exception hierarchy and ErrorMapper protocol for AnimeLab."""

from collections.abc import Mapping
from typing import Any, Protocol, runtime_checkable
from urllib.parse import urlparse

import httpx

from animelab.errors.taxonomy import (
    ACTIONS,
    CATEGORY_I18N_KEYS,
    CODE_I18N_KEYS,
    Action,
    Category,
    ErrorParam,
    Problem,
    message_for_key,
)
from animelab.i18n import t


class AnimeLabError(Exception):
    """Base structured exception for all AnimeLab domain, network, and media errors."""

    def __init__(
        self,
        message: str = "",
        *,
        code: str = "internal_error",
        category: Category = "internal",
        message_key: str | None = None,
        params: Mapping[str, ErrorParam] | None = None,
        action: Action | None = None,
        http_status: int = 500,
        retryable: bool = False,
        domain: str | None = None,
        url: str | None = None,
        retry_after: float | None = None,
        context: Mapping[str, Any] | None = None,
    ) -> None:
        if getattr(self, "_animelab_initialized", False):
            Exception.__init__(self, message)
            return
        self._set_error_metadata(
            code=code,
            category=category,
            message_key=message_key,
            params=params,
            action=action,
            http_status=http_status,
            retryable=retryable,
            domain=domain,
            url=url,
            retry_after=retry_after,
            context=context,
        )
        resolved_message = message or self.localized_message()
        Exception.__init__(self, resolved_message)

    def _set_error_metadata(
        self,
        *,
        code: str = "internal_error",
        category: Category = "internal",
        message_key: str | None = None,
        params: Mapping[str, ErrorParam] | None = None,
        action: Action | None = None,
        http_status: int = 500,
        retryable: bool = False,
        domain: str | None = None,
        url: str | None = None,
        retry_after: float | None = None,
        context: Mapping[str, Any] | None = None,
    ) -> None:
        self._animelab_initialized = True
        self.code = code
        self.category: Category = category
        self.message_key = message_key or CODE_I18N_KEYS.get(code) or CATEGORY_I18N_KEYS[category]
        self.params: dict[str, ErrorParam] = dict(params) if params else {}
        self.action: Action = action or ACTIONS.get(category, "none")
        self.http_status = http_status
        self.retryable = retryable
        self.domain = domain
        self.url = url
        self.retry_after = retry_after
        self.context: dict[str, Any] = dict(context) if context else {}

    def localized_message(self, lang: str | None = None) -> str:
        return message_for_key(self.message_key, lang=lang, params=self.params)

    def to_problem(
        self,
        *,
        lang: str | None = None,
        trace_id: str | None = None,
    ) -> Problem:
        return Problem(
            code=self.code,
            category=self.category,
            messageKey=self.localized_message(lang=lang),
            action=self.action,
            retryAfter=self.retry_after,
            domain=self.domain,
            url=self.url,
            i18nKey=self.message_key,
            params=self.params or None,
            traceId=trace_id or None,
        )

    def to_dict(
        self,
        *,
        lang: str | None = None,
        trace_id: str | None = None,
    ) -> dict[str, Any]:
        problem = self.to_problem(lang=lang, trace_id=trace_id)
        return {
            "error": problem.messageKey,
            "code": self.code,
            "problem": problem.model_dump(),
        }


@runtime_checkable
class ErrorMapper(Protocol):
    """Translates external or transport-layer exceptions into structured `AnimeLabError` instances."""

    def map_error(self, exc: BaseException) -> AnimeLabError | None: ...


class APIProblem(AnimeLabError, RuntimeError):
    """Explicit API error matching the versioned `Problem` contract."""

    def __init__(
        self,
        code: str,
        *,
        status: int = 400,
        category: Category = "validation",
        action: Action | None = None,
        params: Mapping[str, ErrorParam] | None = None,
    ) -> None:
        self.status = status
        i18n_key = CODE_I18N_KEYS.get(code) or CATEGORY_I18N_KEYS[category]
        self._set_error_metadata(
            code=code,
            category=category,
            message_key=i18n_key,
            params=params,
            action=action,
            http_status=status,
            retryable=category in ("network", "rate_limit", "export"),
        )
        self.problem = self.to_problem()
        RuntimeError.__init__(self, self.problem.messageKey)


class VerificationRequired(AnimeLabError, RuntimeError):
    """Raised when an upstream site requires interactive browser or WebView verification."""

    def __init__(self, url: object) -> None:
        url_str = str(url)
        host = urlparse(url_str).hostname or ""
        self._set_error_metadata(
            code="verification_required",
            category="protection",
            message_key="errors.code.verification_required",
            params={"domain": host},
            action="verify",
            http_status=409,
            retryable=False,
            domain=host,
            url=url_str,
        )
        RuntimeError.__init__(self, self.localized_message())

    def to_dict(
        self,
        *,
        lang: str | None = None,
        trace_id: str | None = None,
    ) -> dict[str, Any]:
        message = self.localized_message(lang=lang) if lang is not None else str(self)
        payload: dict[str, Any] = {
            "error": message,
            "code": "verification_required",
            "domain": self.domain or "",
            "url": self.url or "",
        }
        if trace_id is not None:
            payload["problem"] = self.to_problem(lang=lang, trace_id=trace_id).model_dump()
        return payload


class SourceNetworkError(httpx.ConnectError, AnimeLabError):
    """A network failure with a machine-readable DNS/TLS/timeout category."""

    def __init__(self, message: str, kind: str, url: str) -> None:
        self.kind = kind
        host = urlparse(url).hostname or None
        self._set_error_metadata(
            code=f"network_{kind}",
            category="network",
            message_key=CATEGORY_I18N_KEYS["network"],
            action="retry",
            http_status=502,
            retryable=True,
            domain=host,
            url=url,
        )
        httpx.ConnectError.__init__(self, message, request=httpx.Request("GET", url))


class RateLimited(httpx.HTTPStatusError, AnimeLabError):
    """Raised when an upstream host enforces rate limiting (HTTP 429 / backoff)."""

    def __init__(self, response: httpx.Response, delay: float) -> None:
        host = response.request.url.host if response.request else None
        self._set_error_metadata(
            code="rate_limited",
            category="rate_limit",
            message_key="errors.code.rate_limited",
            action="wait",
            http_status=429,
            retryable=True,
            domain=host,
            retry_after=delay,
        )
        msg = t("errors.code.rate_limited")
        httpx.HTTPStatusError.__init__(
            self,
            msg,
            request=response.request,
            response=response,
        )


class SubtitleError(AnimeLabError, ValueError):
    """A known subtitle track could not be downloaded or validated."""

    def __init__(self, message: str, refresh_required: bool = False) -> None:
        self.refresh_required = refresh_required
        self._set_error_metadata(
            code="subtitle_error",
            category="media",
            action="retry",
            http_status=422,
            retryable=refresh_required,
        )
        ValueError.__init__(self, message)


class OutputError(SubtitleError):
    """Post-processing or output profile muxing failure."""

    def __init__(self, message: str, refresh_required: bool = False) -> None:
        super().__init__(message, refresh_required=refresh_required)
        self.code = "output_error"


class UnsupportedMedia(AnimeLabError, ValueError):
    """A required capability/track cannot be preserved, never silently dropped."""

    def __init__(self, message: str = "") -> None:
        self._set_error_metadata(
            code="unsupported_media",
            category="media",
            action="retry",
            http_status=422,
        )
        ValueError.__init__(self, message or self.localized_message())


class MediaUnavailableError(AnimeLabError, ValueError):
    """The remote hoster explicitly reports that the media file expired or was deleted."""

    def __init__(self, message: str = "", *, hoster: str = "", url: str = "") -> None:
        self.hoster = hoster
        self._set_error_metadata(
            code="media_unavailable",
            category="media",
            action="none",
            http_status=410,
            retryable=False,
            url=url or None,
        )
        default_msg = (
            f"Vidéo supprimée ou expirée sur l'hébergeur ({hoster}). Essayez une autre source."
            if hoster
            else "Vidéo supprimée ou expirée sur l'hébergeur. Essayez une autre source."
        )
        ValueError.__init__(self, message or default_msg)


class MediaInterrupted(AnimeLabError, RuntimeError):
    """FFmpeg or media pipeline execution was interrupted or cancelled."""

    def __init__(self, message: str = "") -> None:
        self._set_error_metadata(
            code="media_interrupted",
            category="media",
            action="retry",
            http_status=409,
            retryable=True,
        )
        RuntimeError.__init__(self, message or self.localized_message())


class ResumeMismatch(AnimeLabError, ConnectionError):
    """The new route serves different bytes from the existing partial file."""

    def __init__(self, message: str = "") -> None:
        self._set_error_metadata(
            code="resume_mismatch",
            category="network",
            action="retry",
            http_status=409,
            retryable=True,
        )
        ConnectionError.__init__(self, message or self.localized_message())


class CatalogueError(AnimeLabError, ValueError):
    """Catalogue query, filter, or pagination contract failure."""

    def __init__(self, message: str = "") -> None:
        self._set_error_metadata(
            code="catalogue_error",
            category="validation",
            http_status=400,
        )
        ValueError.__init__(self, message or self.localized_message())


class SelectorMismatch(AnimeLabError, ValueError):
    """A source HTML selector no longer matches upstream markup."""

    def __init__(self, message: str = "") -> None:
        self._set_error_metadata(
            code="selector_mismatch",
            category="media",
            action="retry",
            http_status=502,
        )
        ValueError.__init__(self, message or self.localized_message())


class InvalidSelector(AnimeLabError, ValueError):
    """A recipe selector expression is syntactically invalid."""

    def __init__(self, message: str = "") -> None:
        self._set_error_metadata(
            code="invalid_selector",
            category="validation",
            http_status=400,
        )
        ValueError.__init__(self, message or self.localized_message())


class APIOnlyExtensionError(AnimeLabError, NotImplementedError):
    """Operation unavailable for native API-only APK extension adapters."""

    def __init__(self, message: str = "") -> None:
        self._set_error_metadata(
            code="source_operation_unsupported",
            category="validation",
            message_key="errors.code.source_operation_unsupported",
            http_status=400,
        )
        NotImplementedError.__init__(self, message or self.localized_message())


class SeanimeRuntimeError(AnimeLabError, RuntimeError):
    """Error raised when a Seanime provider execution fails."""

    def __init__(
        self,
        message: str,
        *,
        logs: list[str] | None = None,
        stack: str = "",
    ) -> None:
        self.logs = list(logs or [])
        self.stack = stack
        self._set_error_metadata(
            code="upstream_error",
            category="network",
            message_key="errors.code.upstream_error",
            action="retry",
            http_status=502,
            retryable=True,
        )
        RuntimeError.__init__(self, message)


class SeanimeSyntaxError(SeanimeRuntimeError):
    """Raised when TypeScript transpilation or V8 compilation fails."""

    def __init__(
        self,
        message: str,
        *,
        logs: list[str] | None = None,
        stack: str = "",
    ) -> None:
        super().__init__(message, logs=logs, stack=stack)
        self.code = "extension_runtime_error"
        self.category = "validation"
        self.message_key = CODE_I18N_KEYS["extension_runtime_error"]
        self.http_status = 400


class ProviderError(AnimeLabError, ValueError):
    """External subtitle provider error with HTTP status and optional retry delay."""

    def __init__(
        self,
        message: str,
        code: str = "provider_error",
        status: int = 400,
        retry_after: float | None = None,
    ) -> None:
        self.status = status
        category: Category = (
            "rate_limit" if status == 429 else "network" if status >= 500 else "validation"
        )
        self._set_error_metadata(
            code=code,
            category=category,
            http_status=status,
            retry_after=retry_after,
            retryable=status in (429, 502, 503, 504),
        )
        ValueError.__init__(self, message)


class RecipeVersionError(AnimeLabError, ValueError):
    """Unsupported recipe schema version encountered during parsing or loading."""

    def __init__(self, message: str = "") -> None:
        self._set_error_metadata(
            code="recipe_version_unsupported",
            category="validation",
            http_status=400,
        )
        ValueError.__init__(self, message or self.localized_message())


class PasswordBusy(AnimeLabError):
    """Password hashing work is temporarily at capacity, without recording a failure."""

    def __init__(self, message: str = "") -> None:
        super().__init__(
            message,
            code="password_busy",
            category="rate_limit",
            action="wait",
            http_status=429,
            retryable=True,
        )


# Generic semantic classes for service-level raises
class NetworkError(AnimeLabError):
    def __init__(self, message: str = "", **kwargs: Any) -> None:
        kwargs.setdefault("code", "network_error")
        kwargs.setdefault("category", "network")
        kwargs.setdefault("action", "retry")
        kwargs.setdefault("http_status", 502)
        kwargs.setdefault("retryable", True)
        super().__init__(message, **kwargs)


class ProtectionError(AnimeLabError):
    def __init__(self, message: str = "", **kwargs: Any) -> None:
        kwargs.setdefault("code", "protection_error")
        kwargs.setdefault("category", "protection")
        kwargs.setdefault("action", "verify")
        kwargs.setdefault("http_status", 409)
        super().__init__(message, **kwargs)


class RateLimitError(AnimeLabError):
    def __init__(self, message: str = "", **kwargs: Any) -> None:
        kwargs.setdefault("code", "rate_limited")
        kwargs.setdefault("category", "rate_limit")
        kwargs.setdefault("action", "wait")
        kwargs.setdefault("http_status", 429)
        kwargs.setdefault("retryable", True)
        super().__init__(message, **kwargs)


class MediaError(AnimeLabError):
    def __init__(self, message: str = "", **kwargs: Any) -> None:
        kwargs.setdefault("code", "media_error")
        kwargs.setdefault("category", "media")
        kwargs.setdefault("action", "retry")
        kwargs.setdefault("http_status", 422)
        super().__init__(message, **kwargs)


class ExtensionError(AnimeLabError):
    def __init__(self, message: str = "", **kwargs: Any) -> None:
        kwargs.setdefault("code", "extension_runtime_error")
        kwargs.setdefault("category", "validation")
        kwargs.setdefault("http_status", 400)
        super().__init__(message, **kwargs)


class StoragePermissionError(AnimeLabError, PermissionError):
    def __init__(self, message: str = "", **kwargs: Any) -> None:
        self._set_error_metadata(
            code=kwargs.pop("code", "storage_permission_required"),
            category=kwargs.pop("category", "permission"),
            action=kwargs.pop("action", "storage_settings"),
            http_status=kwargs.pop("http_status", 403),
            **kwargs,
        )
        PermissionError.__init__(self, message or self.localized_message())


class DownloadFolderNotWritable(StoragePermissionError):
    """The download folder refused a write.

    The default message carries no path, so `str(exc)` stays safe to store or show
    to remote users. The HTTP handler names `folder` for local requests only.
    """

    def __init__(self, folder: str) -> None:
        super().__init__(
            code="download_folder_not_writable",
            message_key="errors.code.download_folder_not_writable_private",
        )
        self.folder = folder


class ValidationError(AnimeLabError, ValueError):
    def __init__(self, message: str = "", **kwargs: Any) -> None:
        self._set_error_metadata(
            code=kwargs.pop("code", "validation_error"),
            category=kwargs.pop("category", "validation"),
            http_status=kwargs.pop("http_status", 400),
            **kwargs,
        )
        ValueError.__init__(self, message or self.localized_message())


class ConflictError(AnimeLabError):
    def __init__(self, message: str = "", **kwargs: Any) -> None:
        kwargs.setdefault("code", "conflict_error")
        kwargs.setdefault("category", "conflict")
        kwargs.setdefault("http_status", 409)
        super().__init__(message, **kwargs)


class NotFoundError(AnimeLabError):
    def __init__(self, message: str = "", **kwargs: Any) -> None:
        kwargs.setdefault("code", "not_found_error")
        kwargs.setdefault("category", "not_found")
        kwargs.setdefault("http_status", 404)
        super().__init__(message, **kwargs)
