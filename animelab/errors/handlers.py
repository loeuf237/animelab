"""FastAPI exception handlers, trace-ID correlation, and JSON ErrorContractMiddleware."""

import json
import re
from typing import Any, Awaitable, Callable
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
import httpx
from starlette.exceptions import HTTPException

from animelab.core.diagnostics import (
    bind_log_context,
    current_trace_id,
    get_logger,
    get_trace_id,
    is_structlog_configured,
    telemetry,
    unbind_log_context,
)
from animelab.core.environment import getenv
from animelab.errors.base import (
    APIProblem,
    AnimeLabError,
    DownloadFolderNotWritable,
    RateLimited,
    SeanimeRuntimeError,
    SourceNetworkError,
    VerificationRequired,
)
from animelab.errors.taxonomy import (
    Action,
    CATEGORY_I18N_KEYS,
    Category,
    ErrorParam,
    Problem,
    message_for_key,
    problem_for,
)
from animelab.security.request_origin import is_local
from animelab.i18n import (
    SUPPORTED_LANGUAGES,
    current_lang,
    current_request_lang,
    detect_client_language,
    locale_context,
)

_SAFE_TRACE_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")


def _api_logger() -> Any:
    return get_logger("animelab.api")

ASGIApp = Callable[[dict[str, Any], Callable[[], Awaitable[dict[str, Any]]], Callable[[dict[str, Any]], Awaitable[None]]], Awaitable[None]]


def _extract_header(headers: list[tuple[bytes, bytes]], name: bytes) -> str | None:
    target = name.lower()
    for key, val in headers:
        if key.lower() == target:
            try:
                return val.decode("latin-1")
            except UnicodeDecodeError:
                return None
    return None


def _resolve_or_create_trace_id(raw_header: str | None) -> str:
    if raw_header and _SAFE_TRACE_ID.fullmatch(raw_header.strip()):
        return raw_header.strip()
    return uuid.uuid4().hex[:16]


def install_error_handlers(app: FastAPI) -> None:
    """Register unified exception handlers preserving existing API contracts and redaction."""

    @app.exception_handler(APIProblem)
    async def application_problem(request: Request, exc: APIProblem) -> JSONResponse:
        lang = current_lang()
        trace_id = get_trace_id() or None
        problem = exc.to_problem(lang=lang, trace_id=trace_id)
        return JSONResponse(
            status_code=exc.status,
            content={
                "error": problem.messageKey,
                "code": problem.code,
                "problem": problem.model_dump(),
            },
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        content: dict[str, Any] = {"detail": exc.detail}
        if isinstance(exc.detail, str):
            content["error"] = exc.detail
        return JSONResponse(status_code=exc.status_code, content=content, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Keep FastAPI's locations/types without echoing passwords, URLs or input.
        details = [{k: error[k] for k in ("type", "loc", "msg") if k in error} for error in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": details})

    @app.exception_handler(VerificationRequired)
    async def challenge(request: Request, exc: VerificationRequired) -> JSONResponse:
        lang = current_lang()
        trace_id = get_trace_id() or None
        return JSONResponse(status_code=409, content=exc.to_dict(lang=lang, trace_id=trace_id))

    @app.exception_handler(RateLimited)
    async def rate_limit(request: Request, exc: RateLimited) -> JSONResponse:
        lang = current_lang()
        trace_id = get_trace_id() or None
        delay = float(exc.retry_after or 1)
        problem = exc.to_problem(lang=lang, trace_id=trace_id)
        return JSONResponse(
            status_code=429,
            content={
                "error": problem.messageKey,
                "code": "rate_limited",
                "retryAfter": exc.retry_after,
                "problem": problem.model_dump(),
            },
            headers={"Retry-After": str(max(1, int(delay)))},
        )

    @app.exception_handler(SeanimeRuntimeError)
    async def seanime_runtime_error(request: Request, exc: SeanimeRuntimeError) -> JSONResponse:
        trace_id = get_trace_id() or None
        problem = exc.to_problem(lang=current_lang(), trace_id=trace_id)
        return JSONResponse(
            status_code=502,
            content={"error": str(exc), "code": "upstream_error", "problem": problem.model_dump()},
        )

    @app.exception_handler(httpx.RequestError)
    async def network_error(request: Request, exc: httpx.RequestError) -> JSONResponse:
        lang = current_lang()
        trace_id = get_trace_id() or None
        code = "network_" + exc.kind if isinstance(exc, SourceNetworkError) else "network_error"
        msg = message_for_key(CATEGORY_I18N_KEYS["network"], lang=lang)
        problem = Problem(
            code=code,
            category="network",
            messageKey=msg,
            action="retry",
            i18nKey=CATEGORY_I18N_KEYS["network"],
            traceId=trace_id,
        )
        return JSONResponse(
            status_code=502,
            content={"error": msg, "code": code, "problem": problem.model_dump()},
        )

    @app.exception_handler(httpx.HTTPStatusError)
    async def upstream_error(request: Request, exc: httpx.HTTPStatusError) -> JSONResponse:
        lang = current_lang()
        trace_id = get_trace_id() or None
        if exc.response.extensions.get("animelab_geo_blocked"):
            msg = message_for_key("errors.code.geo_blocked", lang=lang)
            host = exc.request.url.host
            problem = Problem(
                code="geo_blocked",
                category="network",
                messageKey=msg,
                action="retry",
                domain=host,
                i18nKey="errors.code.geo_blocked",
                traceId=trace_id,
            )
            return JSONResponse(
                status_code=502,
                content={
                    "error": msg,
                    "code": "geo_blocked",
                    "domain": host,
                    "problem": problem.model_dump(),
                },
            )
        status = 429 if exc.response.status_code == 429 else 502
        category: Category = "rate_limit" if status == 429 else "network"
        action: Action = "wait" if status == 429 else "retry"
        msg = message_for_key(CATEGORY_I18N_KEYS[category], lang=lang)
        problem = Problem(
            code="upstream_error",
            category=category,
            messageKey=msg,
            action=action,
            i18nKey=CATEGORY_I18N_KEYS[category],
            traceId=trace_id,
        )
        return JSONResponse(
            status_code=status,
            content={"error": msg, "code": "upstream_error", "problem": problem.model_dump()},
        )

    @app.exception_handler(DownloadFolderNotWritable)
    async def download_folder_not_writable(request: Request, exc: DownloadFolderNotWritable) -> JSONResponse:
        lang = current_lang()
        problem = exc.to_problem(lang=lang, trace_id=get_trace_id() or None)
        if is_local(request):
            from animelab.security.policy import anonymize_path

            key = "errors.code.download_folder_not_writable"
            params: dict[str, ErrorParam] = {"path": anonymize_path(exc.folder)}
            problem = problem.model_copy(update={
                "messageKey": message_for_key(key, lang=lang, params=params),
                "i18nKey": key,
                "params": params,
            })
        return JSONResponse(
            status_code=exc.http_status,
            content={"error": problem.messageKey, "code": exc.code, "problem": problem.model_dump()},
        )

    @app.exception_handler(PermissionError)
    async def permission_error(request: Request, exc: PermissionError) -> JSONResponse:
        lang = current_lang()
        trace_id = get_trace_id() or None
        # A shared server's traceback could expose another account's file paths.
        shared = getenv("ANIMELAB_SHARED_WORKER") == "1"
        _api_logger().warning(
            "access_denied",
            route=request.url.path[:120],
            error_type=type(exc).__name__,
            errno=exc.errno,
            trace_id=trace_id or "",
            exc_info=None if shared else exc,
        )
        msg = message_for_key(CATEGORY_I18N_KEYS["permission"], lang=lang)
        problem = Problem(
            code="permission_denied",
            category="permission",
            messageKey=msg,
            i18nKey=CATEGORY_I18N_KEYS["permission"],
            traceId=trace_id,
        )
        return JSONResponse(
            status_code=403,
            content={
                "error": msg,
                "code": "permission_denied",
                "problem": problem.model_dump(),
            },
        )

    @app.exception_handler(AnimeLabError)
    async def animelab_domain_error(request: Request, exc: AnimeLabError) -> JSONResponse:
        lang = current_lang()
        trace_id = get_trace_id() or None
        return JSONResponse(
            status_code=exc.http_status,
            content=exc.to_dict(lang=lang, trace_id=trace_id),
        )

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        lang = current_lang()
        trace_id = get_trace_id() or None
        _api_logger().error(
            "unhandled_api_failure",
            route=request.url.path[:120],
            error_type=type(exc).__name__,
            trace_id=trace_id or "",
            exc_info=exc,
        )
        telemetry.event(
            "server_error",
            code=type(exc).__name__,
            route=request.url.path[:120],
            traceId=trace_id or "",
        )
        problem = problem_for(500, {}, trace_id=trace_id, lang=lang)
        headers = {"X-Animan-API-Version": "1"}
        if trace_id:
            headers["X-Request-ID"] = trace_id
        return JSONResponse(
            status_code=500,
            content={"error": problem.messageKey, "problem": problem.model_dump()},
            headers=headers,
        )


class ErrorContractMiddleware:
    """Normalize JSON failures and propagate trace_id; never buffer videos, SSE or success feeds."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        if scope["type"] != "http" or not str(scope.get("path", "")).startswith("/api/"):
            await self.app(scope, receive, send)
            return

        req_headers = list(scope.get("headers", []))
        trace_id = _resolve_or_create_trace_id(_extract_header(req_headers, b"x-request-id"))
        trace_token = current_trace_id.set(trace_id)
        if is_structlog_configured():
            bind_log_context(trace_id=trace_id)

        # Preserve explicit Accept-Language in isolated test apps without i18n_middleware.
        lang_fallback_ctx = None
        if not current_request_lang.get():
            accept_lang = _extract_header(req_headers, b"accept-language")
            if accept_lang and accept_lang.strip():
                detected = detect_client_language(accept_lang)
                if detected in SUPPORTED_LANGUAGES:
                    lang_fallback_ctx = locale_context(detected)
                    lang_fallback_ctx.__enter__()

        start: dict[str, Any] | None = None
        chunks: list[bytes] = []
        pending = False

        async def wrapped(message: dict[str, Any]) -> None:
            nonlocal start, pending
            if message["type"] == "http.response.start":
                start = message.copy()
                headers = list(message.get("headers", []))
                has_trace_header = any(k.lower() == b"x-request-id" for k, _ in headers)
                if not has_trace_header:
                    headers.append((b"x-request-id", trace_id.encode("ascii")))
                headers.append((b"x-animan-api-version", b"1"))
                start["headers"] = headers
                content_type = dict((k.lower(), v) for k, v in headers).get(b"content-type", b"")
                pending = int(start["status"]) >= 400 and b"application/json" in content_type
                if not pending:
                    await send(start)
            elif message["type"] == "http.response.body" and pending and start is not None:
                chunks.append(message.get("body", b""))
                if message.get("more_body"):
                    return
                body = b"".join(chunks)
                try:
                    payload = json.loads(body)
                    if isinstance(payload, dict):
                        payload.setdefault(
                            "problem",
                            problem_for(
                                int(start["status"]),
                                payload,
                                str(scope.get("path", "")),
                                trace_id=trace_id,
                                lang=current_lang(),
                            ).model_dump(),
                        )
                        body = json.dumps(payload, ensure_ascii=False).encode()
                except (ValueError, TypeError):
                    pass
                start["headers"] = [
                    (k, v) for k, v in start["headers"] if k.lower() != b"content-length"
                ] + [(b"content-length", str(len(body)).encode())]
                await send(start)
                await send({"type": "http.response.body", "body": body})
            else:
                await send(message)

        try:
            await self.app(scope, receive, wrapped)
        finally:
            if lang_fallback_ctx is not None:
                lang_fallback_ctx.__exit__(None, None, None)
            current_trace_id.reset(trace_token)
            if is_structlog_configured():
                unbind_log_context("trace_id")
