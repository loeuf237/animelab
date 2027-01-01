"""Structured error taxonomy, i18n key mapping, and RFC 9457-aligned Problem schema."""

from collections.abc import Mapping
from typing import Any, Literal

from pydantic import BaseModel

from animelab.i18n import t, translator

Category = Literal[
    "protection",
    "network",
    "rate_limit",
    "media",
    "permission",
    "export",
    "validation",
    "conflict",
    "not_found",
    "internal",
]

Action = Literal[
    "verify",
    "retry",
    "wait",
    "storage_settings",
    "retry_export",
    "open_site",
    "none",
]

ErrorParam = str | int | float | bool

ACTIONS: frozendict[Category, Action] = frozendict({
    "protection": "verify",
    "network": "retry",
    "rate_limit": "wait",
    "media": "retry",
    "export": "retry_export",
})

CATEGORY_I18N_KEYS: frozendict[Category, str] = frozendict({
    "protection": "errors.category.protection",
    "network": "errors.category.network",
    "rate_limit": "errors.category.rate_limit",
    "media": "errors.category.media",
    "permission": "errors.category.permission",
    "export": "errors.category.export",
    "validation": "errors.category.validation",
    "conflict": "errors.category.conflict",
    "not_found": "errors.category.not_found",
    "internal": "errors.category.internal",
})

CODE_I18N_KEYS: frozendict[str, str] = frozendict({
    "extension_reference_budget": "errors.code.extension_reference_budget",
    "extension_reference_invalid": "errors.code.extension_reference_invalid",
    "extension_reference_too_large": "errors.code.extension_reference_too_large",
    "source_operation_unsupported": "errors.code.source_operation_unsupported",
    "extension_untrusted": "errors.code.extension_untrusted",
    "extension_abi_incompatible": "errors.code.extension_abi_incompatible",
    "extension_runtime_unavailable": "errors.code.extension_runtime_unavailable",
    "extension_runtime_timeout": "errors.code.extension_runtime_timeout",
    "extension_runtime_busy": "errors.code.extension_runtime_busy",
    "extension_runtime_error": "errors.code.extension_runtime_error",
    "cancelled": "errors.code.cancelled",
    "verification_route_changed": "errors.code.verification_route_changed",
    "verification_cancelled": "errors.code.verification_cancelled",
    "verification_mode_unavailable": "errors.code.verification_mode_unavailable",
    "verification_required": "errors.code.verification_required",
    "rate_limited": "errors.code.rate_limited",
    "geo_blocked": "errors.code.geo_blocked",
    "storage_permission_required": "errors.code.storage_permission_required",
    "csrf_rejected": "errors.code.csrf_rejected",
    "upstream_error": "errors.code.upstream_error",
})

MESSAGES: dict[str, str] = {
    str(key): str(val)
    for key, val in translator.get_namespace("errors", "fr").get("category", {}).items()
}


class Problem(BaseModel):
    code: str
    category: Category
    messageKey: str
    action: Action = "none"
    retryAfter: float | None = None
    domain: str | None = None
    url: str | None = None
    i18nKey: str | None = None
    params: dict[str, ErrorParam] | None = None
    traceId: str | None = None


def message_for_key(
    i18n_key: str,
    *,
    lang: str | None = None,
    params: Mapping[str, ErrorParam] | None = None,
) -> str:
    """Render an error i18n key with optional formatting parameters."""
    fmt: dict[str, Any] = dict(params) if params else {}
    return t(i18n_key, lang=lang, **fmt)


def problem_for(
    status: int,
    payload: Mapping[str, Any],
    path: str = "",
    *,
    category: Category | None = None,
    trace_id: str | None = None,
    lang: str | None = None,
) -> Problem:
    """Build a normalized `Problem` payload from an HTTP status and JSON body."""
    raw_code = payload.get("code")
    code = str(raw_code) if isinstance(raw_code, str) and raw_code else ""
    resolved_category: Category
    if category is not None:
        resolved_category = category
    elif code == "verification_required":
        resolved_category = "protection"
    elif code == "storage_permission_required":
        resolved_category = "permission"
    elif code == "export_failed":
        resolved_category = "export"
    elif status == 429:
        resolved_category = "rate_limit"
    elif status == 403:
        resolved_category = "permission"
    elif status == 404:
        resolved_category = "not_found"
    elif status in (400, 422, 413):
        resolved_category = "validation"
    elif status == 409:
        resolved_category = "conflict"
    elif status in (502, 503, 504):
        resolved_category = "network"
    else:
        resolved_category = "internal"

    effective_code = code or f"{resolved_category}_error"
    i18n_key = CODE_I18N_KEYS.get(effective_code, CATEGORY_I18N_KEYS[resolved_category])

    raw_domain = payload.get("domain")
    domain_val = str(raw_domain) if isinstance(raw_domain, str) and raw_domain else None
    raw_url = payload.get("url")
    url_val = str(raw_url) if isinstance(raw_url, str) and raw_url else None
    raw_retry = payload.get("retryAfter")
    retry_after = float(raw_retry) if isinstance(raw_retry, (int, float)) else None

    params: dict[str, ErrorParam] | None = None
    if effective_code == "verification_required" and domain_val is not None:
        params = {"domain": domain_val}

    rendered = message_for_key(i18n_key, lang=lang, params=params)
    if effective_code not in CODE_I18N_KEYS and resolved_category in MESSAGES and lang in (None, "fr"):
        # Preserve exact compatibility if MESSAGES is inspected/overridden.
        rendered = t(CATEGORY_I18N_KEYS[resolved_category], lang=lang)

    return Problem(
        code=effective_code,
        category=resolved_category,
        messageKey=rendered,
        action="storage_settings" if effective_code == "storage_permission_required"
        else ACTIONS.get(resolved_category, "none"),
        retryAfter=retry_after,
        domain=domain_val,
        url=url_val,
        i18nKey=i18n_key,
        params=params,
        traceId=trace_id or None,
    )
