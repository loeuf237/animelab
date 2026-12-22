"""Synchronous, async, and streaming client facades backed by `SourceHTTPService`."""
from __future__ import annotations

import asyncio
from functools import partial
import time
from urllib.parse import urljoin, urlparse

lazy from curl_cffi.requests.exceptions import RequestException as CurlRequestError
lazy import httpx

from animelab.errors import RateLimited, SourceNetworkError, VerificationRequired
from animelab.services.network.challenges import (
    _looks_like_html_bytes,
    network_error_kind,
    response_headers,
    retry_delay,
)


class SourceClient:
    def __init__(self, service, headers=None, timeout=30.0, follow_redirects=True, cookies=None, **options):
        self.service = service
        self.headers = dict(headers or {})
        self.cookies = cookies or {}
        self.timeout = timeout
        self.follow_redirects = follow_redirects
        self.event_hooks = options.get("event_hooks") or {}
        self.url_validator = options.get("url_validator")

    def request(self, method, url, **kwargs):
        headers = {**self.headers, **dict(kwargs.pop("headers", {}) or {})}
        follow = kwargs.pop("follow_redirects", kwargs.pop("allow_redirects", self.follow_redirects))
        return self.service.request(
            method,
            url,
            headers=headers,
            cookies=kwargs.pop("cookies", self.cookies),
            timeout=kwargs.pop("timeout", self.timeout),
            follow_redirects=follow,
            _url_validator=self.url_validator,
            **kwargs,
        )

    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)

    def post(self, url, **kwargs):
        return self.request("POST", url, **kwargs)

    def head(self, url, **kwargs):
        return self.request("HEAD", url, **kwargs)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass  # The service, rather than the short-lived facade, owns connections.


class AsyncSourceClient(SourceClient):
    async def request(self, method, url, **kwargs):
        # Hooks remain supported for callers with additional URL checks.
        for hook in self.event_hooks.get("request", []):
            await hook(httpx.Request(method, url))
        maximum = kwargs.pop("max_response_bytes", None)
        if maximum is not None:
            if type(maximum) is not int or maximum < 1:
                raise ValueError("Invalid response byte budget")
            headers = kwargs.pop("headers", {})
            retry_safe = kwargs.pop("retry_safe", False)
            for attempt in range(2):
                chunks, total = [], 0
                async with self.stream(method, url, headers=headers, _allow_html=True, **kwargs) as response:
                    async for chunk in response.aiter_bytes():
                        total += len(chunk)
                        if total > maximum:
                            raise ValueError("La réponse dépasse la taille autorisée.")
                        chunks.append(chunk)
                    # curl has already decoded HTTP content encodings. Do not ask
                    # HTTPX to decompress the resulting bytes a second time.
                    pairs = (
                        response.headers.multi_items()
                        if hasattr(response.headers, "multi_items")
                        else response.headers.items()
                    )
                    safe_headers = [
                        (key, value)
                        for key, value in pairs
                        if key.lower() not in ("content-encoding", "content-length")
                    ]
                    buffered = httpx.Response(
                        response.status_code,
                        headers=safe_headers,
                        content=b"".join(chunks),
                        request=response.request,
                    )
                    self.service.classify(self.service.state(str(buffered.url)), buffered, str(buffered.url))
                if (
                    not buffered.extensions.get("animelab_geo_blocked")
                    or attempt
                    or not (method.upper() in ("GET", "HEAD") or retry_safe)
                    or not await asyncio.to_thread(self.service.rotate_proxy, buffered.url.host, automatic=True)
                ):
                    return buffered
        call = partial(super().request, method, url, **kwargs)
        return await asyncio.get_running_loop().run_in_executor(self.service.executor, call)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def aclose(self):
        pass

    def build_request(self, method, url, **kwargs):
        return httpx.Request(method, url, headers={**self.headers, **kwargs.pop("headers", {})}, **kwargs)

    async def send(self, request, stream=False):
        if stream:
            context = self.service._stream_class()(self, request.method, str(request.url), dict(request.headers))
            response = await context.__aenter__()
            response._context = context
            return response
        return await self.request(request.method, str(request.url), headers=dict(request.headers))

    def stream(self, method, url, headers=None, **kwargs):
        return self.service._stream_class()(self, method, url, {**self.headers, **dict(headers or {})}, kwargs)


class SourceStream:
    def __init__(self, client, method, url, headers, kwargs=None):
        self.client, self.method, self.url = client, method, str(url)
        self.headers = dict(httpx.Headers(headers))
        self.kwargs = kwargs or {}
        self.lease = None
        self.raw = None
        self.response = None

    def open(self):
        for attempt in range(2):
            try:
                return self._open()
            except httpx.HTTPStatusError as exc:
                if attempt or self.method.upper() not in ("GET", "HEAD"):
                    raise
                if not exc.response.extensions.get("animelab_geo_blocked"):
                    raise
                domain = exc.request.url.host
                if not self.client.service.rotate_proxy(domain, automatic=True):
                    raise

    def _open(self):
        service = self.client.service
        url = self.url
        method = self.method
        kwargs = dict(self.kwargs)
        allow_html = kwargs.pop("_allow_html", False)
        follow_ssl = kwargs.pop("_follow_ssl_redirects", True)
        verifying = kwargs.pop("verify_challenge", False)
        for _ in range(7):
            if self.client.url_validator:
                self.client.url_validator(url)
            if hasattr(service, "_ensure_syntactic_safe_url") and service._is_safe_url is type(service)._is_safe_url:
                service._ensure_syntactic_safe_url(url)
            elif not service._is_safe_url(url):
                raise ValueError("URL source non autorisée")
            state = service.state(url)
            if service.verification_required(state, url, verifying):
                raise VerificationRequired(state.blocked_url)
            service.pace(state)
            self.lease = service.lease(state)
            transport = self.lease.__enter__()
            try:
                with service._pin_dns(transport, state, url):
                    self.raw = transport.request(
                        method,
                        url,
                        headers=service.identity_headers(state, self.headers),
                        stream=True,
                        allow_redirects=False,
                        timeout=service.timeout(self.client.timeout),
                        **kwargs,
                    )
                response = httpx.Response(
                    self.raw.status_code,
                    headers=response_headers(self.raw),
                    request=httpx.Request(method, self.raw.url),
                )
                service.classify(state, response, url, streaming=True)
                if (
                    self.client.follow_redirects
                    and response.status_code in (301, 302, 303, 307, 308)
                    and response.headers.get("location")
                ):
                    target = urljoin(url, response.headers["location"])
                    if follow_ssl or urlparse(target).scheme == urlparse(url).scheme:
                        if (urlparse(target).scheme, urlparse(target).netloc) != (
                            urlparse(url).scheme,
                            urlparse(url).netloc,
                        ):
                            self.headers.pop("authorization", None)
                            self.headers.pop("cookie", None)
                        if (response.status_code == 303 and method.upper() != "HEAD") or (
                            method.upper() == "POST" and response.status_code in (301, 302)
                        ):
                            method = "GET"
                            for key in ("content", "data", "json"):
                                kwargs.pop(key, None)
                            for key in ("content-type", "content-length", "transfer-encoding"):
                                self.headers.pop(key, None)
                        self.close()
                        kwargs.pop("params", None)
                        url = target
                        continue
                # HTML is never a media stream; inspect initial bytes before rejecting disguised binary segments.
                content_type = response.headers.get("content-type", "").lower()
                if not allow_html and response.status_code != 429 and (
                    "text/html" in content_type or response.status_code in (403, 451)
                ):
                    raw_iter = iter(self.raw.iter_content())
                    if response.status_code in (403, 451):
                        body = bytearray()
                        for chunk in raw_iter:
                            body.extend(chunk)
                            if len(body) >= 65536:
                                break
                        response = httpx.Response(
                            response.status_code,
                            headers=response.headers,
                            content=bytes(body),
                            request=response.request,
                        )
                        service.classify(state, response, url)
                        if _looks_like_html_bytes(bytes(body)):
                            raise httpx.HTTPStatusError(
                                "Réponse HTML reçue à la place du média",
                                request=response.request,
                                response=response,
                            )
                        response.raise_for_status()
                    else:
                        prefix = bytearray()
                        for chunk in raw_iter:
                            prefix.extend(chunk)
                            if len(prefix) >= 2048:
                                break
                        if not prefix or _looks_like_html_bytes(bytes(prefix)):
                            body = bytearray(prefix)
                            if len(body) < 65536:
                                for chunk in raw_iter:
                                    body.extend(chunk)
                                    if len(body) >= 65536:
                                        break
                            response = httpx.Response(
                                response.status_code,
                                headers=response.headers,
                                content=bytes(body),
                                request=response.request,
                            )
                            service.classify(state, response, url)
                            raise httpx.HTTPStatusError(
                                "Réponse HTML reçue à la place du média",
                                request=response.request,
                                response=response,
                            )
                        self.response = SourceStreamResponse(
                            self,
                            response,
                            initial_chunks=[bytes(prefix)],
                            raw_iter=raw_iter,
                        )
                        return self.response
                if response.status_code == 429:
                    delay = retry_delay(response.headers.get("retry-after"))
                    with state.condition:
                        state.cooldown = max(state.cooldown, time.monotonic() + delay)
                    raise RateLimited(response, delay)
                if not allow_html and response.status_code in (403, 451):
                    response.raise_for_status()
                self.response = SourceStreamResponse(self, response)
                return self.response
            except CurlRequestError as exc:
                self.close()
                kind = network_error_kind(exc)
                state.last_error = kind
                raise SourceNetworkError(f"Erreur réseau ({kind}) pour {state.domain}", kind, url) from exc
            except BaseException:
                self.close()
                raise
        raise ValueError("Trop de redirections")

    def close(self):
        try:
            if self.raw is not None:
                self.raw.close()
                self.raw = None
        finally:
            if self.lease is not None:
                lease, self.lease = self.lease, None
                lease.__exit__(None, None, None)

    async def __aenter__(self):
        for hook in self.client.event_hooks.get("request", []):
            await hook(httpx.Request(self.method, self.url))
        # Shield initialization so cancellation cannot abandon an acquired lease.
        opening = asyncio.ensure_future(
            asyncio.get_running_loop().run_in_executor(self.client.service.executor, self.open)
        )
        try:
            return await asyncio.shield(opening)
        except asyncio.CancelledError:
            await opening
            await asyncio.to_thread(self.close)
            raise

    async def __aexit__(self, *args):
        await asyncio.to_thread(self.close)


_STREAM_END = sentinel("_STREAM_END")


class SourceStreamResponse:
    def __init__(self, context, response, initial_chunks=None, raw_iter=None):
        self._context, self._response = context, response
        self.status_code, self.headers, self.url = response.status_code, response.headers, response.url
        self.request = response.request
        self._initial_chunks = list(initial_chunks or ())
        self._raw_iter = raw_iter

    def raise_for_status(self):
        self._response.raise_for_status()

    async def aiter_bytes(self, chunk_size=65536):
        while self._initial_chunks:
            buffered = self._initial_chunks.pop(0)
            for offset in range(0, len(buffered), chunk_size):
                yield buffered[offset : offset + chunk_size]
        iterator = self._raw_iter if self._raw_iter is not None else iter(self._context.raw.iter_content())
        self._raw_iter = None
        while True:
            try:
                chunk = await asyncio.to_thread(next, iterator, _STREAM_END)
            except CurlRequestError as exc:
                kind = network_error_kind(exc)
                raise SourceNetworkError(
                    f"Lecture du média interrompue ({kind}) pour {self.url.host}",
                    kind,
                    str(self.url),
                ) from exc
            if chunk is _STREAM_END:
                return
            for offset in range(0, len(chunk), chunk_size):
                yield chunk[offset : offset + chunk_size]

    async def aiter_raw(self, chunk_size=65536):
        async for chunk in self.aiter_bytes(chunk_size):
            yield chunk

    async def aclose(self):
        await asyncio.to_thread(self._context.close)
