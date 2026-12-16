"""HTTP challenge detection, HTML/geo-block classification, and transport helpers."""
from __future__ import annotations

from email.utils import parsedate_to_datetime
import re
import time

import httpx

from animelab.errors import VerificationRequired


def _looks_like_html_bytes(data: bytes) -> bool:
    """Return True only when payload bytes look like HTML/XML text rather than binary media."""
    if not data:
        return False
    sample = data[:512]
    if b"\x00" in sample:
        return False
    control_count = sum(1 for b in sample if b < 9 or (13 < b < 32) or b == 127)
    if len(sample) > 0 and control_count / len(sample) > 0.10:
        return False
    stripped = data[:2048].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    if stripped.startswith((
        b"<!doctype",
        b"<html",
        b"<head",
        b"<body",
        b"<title",
        b"<meta",
        b"<script",
        b"<!--",
        b"<?xml",
    )):
        return True
    head = data[:2048].lower()
    return any(marker in head for marker in (
        b"<!doctype html",
        b"<html",
        b"<head>",
        b"<body>",
        b"<title>",
        b"/cdn-cgi/challenge-platform/",
        b"ddos-guard",
    ))


def network_error_kind(error) -> str:
    message = str(error).lower()
    return (
        "tls"
        if any(word in message for word in ("certificate", "ssl", "tls"))
        else "dns"
        if "resolve" in message
        else "timeout"
        if "timed out" in message or "timeout" in message
        else "network"
    )


def retry_delay(value, attempt: int = 0) -> float:
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        try:
            return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
        except (TypeError, ValueError, OverflowError):
            return min(8.0, 0.5 * 2 ** attempt)


def response_headers(raw) -> httpx.Headers:
    headers = httpx.Headers(raw.headers.multi_items())
    # curl has already decompressed the body. Leaving Content-Encoding here
    # would make httpx (and downstream clients) decompress it a second time.
    if headers.get("content-encoding", "identity").lower() != "identity":
        headers.pop("content-encoding", None)
        headers.pop("content-length", None)
    return headers


def classify_response(state, response, url, streaming: bool = False) -> None:
    html = "text/html" in response.headers.get("content-type", "").lower()
    body = response.text[:65536].lower() if html and not streaming else ""
    challenge = response.headers.get("cf-mitigated", "").lower() == "challenge"
    # A hard WAF refusal may affect only one file. Keep offering a browser,
    # but do not let a failed optional episodes.js poison the whole source.
    access_refusal = (
        not streaming
        and html
        and (
            (response.status_code in (403, 503) and response.headers.get("server", "").lower() == "cloudflare")
            or ("cf-error-details" in body and "you have been blocked" in body)
        )
    )
    # Do not treat every 403/503 or every Cloudflare-served response as a challenge.
    challenge = challenge or (
        html
        and ("/cdn-cgi/challenge-platform/" in body)
        and ("cf-chl-" in body or "just a moment" in body)
    )
    # Interstitials and explicit access blocks, including non-Cloudflare providers.
    # A CAPTCHA widget on a normal catalogue is not a verification page.
    challenge = challenge or (
        html
        and (
            "/.well-known/ddos-guard/js-challenge/" in body
            or ("checking your browser" in body and "ddos-guard" in body)
            or (
                any(marker in body for marker in ("g-recaptcha", "h-captcha", "captcha-delivery.com"))
                and (
                    response.status_code in (403, 503)
                    or any(
                        title in body
                        for title in ("<title>verify", "<title>security check", "<title>are you human")
                    )
                )
            )
        )
    )
    if not streaming and not response.headers.get("cf-mitigated") and response.status_code in (403, 451):
        text = " ".join(re.sub(r"<[^>]+>", " ", response.text[:65536].lower()).split())
        if (
            any(
                marker in text
                for marker in (
                    "not available in your country",
                    "not available in your region",
                    "not available in your location",
                    "geographic restriction",
                    "geographical restriction",
                    "geo-blocked",
                    "geoblocked",
                    "indisponible dans votre pays",
                    "indisponible dans votre région",
                    "banned your country",
                    "banned the country or region",
                )
            )
            or re.search(r"\berror\s*(?:code\s*)?:?\s*1009\b", text)
        ):
            response.extensions["animelab_geo_blocked"] = True
            with state.condition:
                state.last_error = "geo_blocked"
            return
    if challenge or access_refusal:
        with state.condition:
            # A response already in flight must not downgrade a challenge
            # recorded by another request to a file-only refusal.
            if challenge or not state.blocked_url or state.blocked_scope != "domain":
                state.blocked_url = str(url)
                state.blocked_scope = "domain" if challenge else "url"
            state.last_error = "challenge"
        raise VerificationRequired(url)
    if not streaming:
        with state.condition:
            state.last_error = None if response.status_code < 400 else f"http_{response.status_code}"
