from animelab.api.contracts import ContractRoute
"""Local browser verification and safe transport diagnostics."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from animelab.security.request_origin import is_local, local_only
lazy from animelab.services.network.verification.browser import browser_verification
lazy from animelab.services.downloads.manager import download_manager
lazy from animelab.services.network.proxy_pool import proxy_pool
lazy from animelab.services.network import http as source_http_module

router = APIRouter(route_class=ContractRoute, prefix="/api/network")


@router.get("/proxy-pool")
async def public_proxies(request: Request):
    return proxy_pool.snapshot()


@router.post("/proxy-pool/settings")
async def proxy_pool_settings(request: Request):
    local_only(request)
    try:
        saved = proxy_pool.set_options(await request.json())
        if saved["automatic"] and not saved["healthy"] and saved["total"]:
            await proxy_pool.check()
        return proxy_pool.snapshot()
    except (ValueError, TypeError, AttributeError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/proxy-pool/refresh")
async def refresh_proxies(request: Request):
    local_only(request)
    await proxy_pool.refresh()
    return proxy_pool.snapshot()


@router.post("/proxy-pool/check")
async def check_proxies(request: Request):
    local_only(request)
    await proxy_pool.check()
    return proxy_pool.snapshot()


@router.post("/proxy-pool/import")
async def import_proxies(request: Request):
    local_only(request)
    # Read incrementally rather than loading an unbounded upload into memory.
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > 1024 * 1024:
            raise HTTPException(413, "Le fichier JSON dépasse 1 Mo")
    try:
        import json
        return proxy_pool.import_json(json.loads(raw))
    except (ValueError, TypeError, AttributeError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/proxy-pool/import")
async def clear_imported_proxies(request: Request):
    local_only(request)
    return proxy_pool.clear_imported()


class StartVerification(BaseModel):
    domain: str = Field(pattern=r"^[A-Za-z0-9.-]+$", max_length=253)
    browser: str | None = None
    mode: str = "auto"


class OpenWebView(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    browser: str | None = None
    mode: str = "auto"


@router.post("/proxy-pool/rotate")
async def rotate_proxy(body: StartVerification, request: Request):
    local_only(request)
    source_http = source_http_module.source_http
    domain = body.domain.lower()
    # A domain must have been contacted by the application, not supplied as a new URL.
    with source_http._lock:
        known = domain in source_http._domains
    if not known:
        raise HTTPException(400, "Aucune session connue pour cette source")
    if source_http.state('https://' + domain).last_error != 'geo_blocked':
        raise HTTPException(409, 'Le changement de proxy est réservé aux blocages géographiques identifiés.')
    if not proxy_pool.snapshot()["healthy"]:
        if not proxy_pool.entries:
            await proxy_pool.refresh()
        else:
            await proxy_pool.check()
    try:
        async with browser_verification._lock:
            if any(job["domain"] == domain for job in browser_verification.jobs.values()):
                raise HTTPException(409, "Fermez la fenêtre de vérification avant de changer de proxy")
            source_http.rotate_proxy(domain)
        resumed = download_manager.resume_verified_domain(domain)
        return {"success": True, "domain": domain, "resumed": resumed}
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


def verification_only(request):
    # A configured headless executable may run inside an authenticated account's
    # isolated engine. Remote users never choose executables or open host windows.
    if not is_local(request) and not browser_verification.remote_headless():
        raise HTTPException(403, 'Verification requires a local client or an administrator-configured headless account engine')


@router.get("/sessions")
async def sessions(request: Request):
    await browser_verification.expire()
    return browser_verification.options(client_local=is_local(request))


@router.post("/verification")
async def start(body: StartVerification, request: Request):
    verification_only(request)
    try:
        return await browser_verification.start(body.domain, body.browser, body.mode)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/webview/open")
async def open_webview(body: OpenWebView, request: Request):
    local_only(request)
    try:
        return await browser_verification.open_url(body.url, browser=body.browser, mode=body.mode)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/verification/{job_id}/complete")
async def complete(job_id: str, request: Request):
    verification_only(request)
    try:
        result = await browser_verification.complete(job_id)
        if "resumed" not in result:
            result["resumed"] = download_manager.resume_verified_domain(result["domain"])
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get('/verification/{job_id}/status')
async def verification_status(job_id: str, request: Request):
    verification_only(request)
    try:
        return browser_verification.status(job_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get('/browser-settings')
async def browser_settings(request: Request):
    local_only(request)
    if browser_verification.platform == 'android':
        raise HTTPException(409, 'Android uses the system WebView for verification')
    return browser_verification.configuration.snapshot()


@router.post('/browser-settings')
async def save_browser_settings(request: Request):
    local_only(request)
    if browser_verification.platform == 'android':
        raise HTTPException(409, 'Android uses the system WebView for verification')
    if browser_verification.jobs:
        raise HTTPException(409, 'Close verification windows before changing browser settings')
    try:
        return browser_verification.configuration.save(await request.json())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class CookieImportBrowserRequest(BaseModel):
    browser: str | None = None
    profile: str | None = None
    domain: str | None = None


class CookieImportFileRequest(BaseModel):
    content: str = Field(min_length=1, max_length=2 * 1024 * 1024)
    domain: str | None = None


@router.post('/verification/sessions/clear')
async def clear_verification_sessions(request: Request):
    local_only(request)
    if browser_verification.jobs:
        raise HTTPException(409, 'Close verification windows before clearing saved sessions')
    from animelab.services.network.verification.platform import clear_persistent_profile
    from animelab.services.network.verification.browser_import import clear_engine_cookies
    profile_removed = False
    if browser_verification.platform != 'android':
        profile_removed = clear_persistent_profile()
    cookies_cleared = clear_engine_cookies(source_http_module.source_http)
    return {'success': True, 'profileRemoved': profile_removed, 'cookiesCleared': cookies_cleared}


@router.get('/cookie-import/browsers')
async def list_cookie_import_browsers(request: Request):
    local_only(request)
    if browser_verification.platform == 'android':
        return {'available': False, 'enabled': False, 'browsers': []}
    cfg = browser_verification.configuration.snapshot()
    from animelab.services.network.verification.browser_import import detect_cookie_browsers
    return {
        'available': True,
        'enabled': bool(cfg.get('importBrowserCookies', True)),
        'selectedBrowser': cfg.get('cookieSourceBrowser', ''),
        'browsers': detect_cookie_browsers(),
    }


def _cookie_import_domains(requested_domain: str | None) -> set[str]:
    if requested_domain and requested_domain.strip():
        clean = requested_domain.strip().lower()
        domains = {clean}
        labels = [part for part in clean.split('.') if part]
        if len(labels) >= 2:
            apex = '.'.join(labels[-2:])
            domains |= {apex, f'www.{apex}', f'm.{apex}'}
        try:
            from animelab.services.sources.plugins import native_plugin_manager

            for d in native_plugin_manager.get_all_allowed_domains():
                if d == clean or (len(labels) >= 2 and (d == '.'.join(labels[-2:]) or d.endswith('.' + '.'.join(labels[-2:])))):
                    domains.add(d)
        except Exception:
            pass
        return domains
    return browser_verification._known_source_domains()


def _resume_imported_domains(result: dict, requested_domain: str | None) -> int:
    if not result.get('imported'):
        return 0
    to_resume = set(result.get('touchedDomains') or ()) | set(result.get('domains') or ())
    if requested_domain and requested_domain.strip():
        to_resume.add(requested_domain.strip().lower())
    resumed = 0
    for dom in sorted(to_resume):
        try:
            resumed += int(download_manager.resume_verified_domain(dom) or 0)
        except Exception:
            pass
    return resumed


@router.post('/cookie-import/browser')
async def import_cookies_from_browser_api(body: CookieImportBrowserRequest, request: Request):
    local_only(request)
    if browser_verification.platform == 'android':
        raise HTTPException(409, 'Browser cookie import is only available on desktop')
    cfg = browser_verification.configuration.snapshot()
    if not cfg.get('importBrowserCookies', True):
        raise HTTPException(409, 'Enable browser session import in Settings first')
    browser = (body.browser or cfg.get('cookieSourceBrowser') or '').strip()
    if not browser:
        raise HTTPException(400, 'Select a compatible browser to import from')
    import asyncio
    from animelab.services.network.verification.browser_import import import_from_browser
    try:
        result = await asyncio.to_thread(
            import_from_browser,
            browser,
            source_http_module.source_http,
            _cookie_import_domains(body.domain),
            profile=body.profile,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    resumed = _resume_imported_domains(result, body.domain)
    return {'success': True, 'resumed': resumed, **result}


@router.post('/cookie-import/file')
async def import_cookies_from_file_api(body: CookieImportFileRequest, request: Request):
    local_only(request)
    if browser_verification.platform == 'android':
        raise HTTPException(409, 'Browser cookie import is only available on desktop')
    cfg = browser_verification.configuration.snapshot()
    if not cfg.get('importBrowserCookies', True):
        raise HTTPException(409, 'Enable browser session import in Settings first')
    from animelab.services.network.verification.browser_import import import_from_netscape_file
    try:
        result = import_from_netscape_file(
            body.content,
            source_http_module.source_http,
            _cookie_import_domains(body.domain),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    resumed = _resume_imported_domains(result, body.domain)
    return {'success': True, 'resumed': resumed, **result}


@router.delete("/verification/{job_id}")
async def cancel(job_id: str, request: Request):
    verification_only(request)
    await browser_verification.cancel(job_id)
    return {"success": True}


@router.post("/recheck")
async def recheck(body: StartVerification, request: Request):
    """Probe only a known blocked URL; a manual visit does not imply clearance."""
    verification_only(request)
    source_http = source_http_module.source_http
    state = source_http.state("https://" + body.domain)
    with state.condition:
        url = state.blocked_url
        generation = state.generation
    if url:
        import httpx
        try:
            response = await source_http.async_client().get(url, bypass_cache=True, verify_challenge=True)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise HTTPException(502, f"La source refuse encore l’accès (HTTP {exc.response.status_code})") from exc
        except httpx.RequestError as exc:
            raise HTTPException(502, "La source est injoignable ; réessayez plus tard") from exc
        with state.condition:
            if state.generation == generation and state.blocked_url == url:
                state.blocked_url = None
                state.last_error = None
                state.generation += 1
    return {"success": True, "domain": body.domain, "resumed": download_manager.resume_verified_domain(body.domain)}
