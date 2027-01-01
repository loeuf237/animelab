import asyncio
import importlib
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path

import os
from animelab.core.environment import getenv, update_environment
from animelab.core.diagnostics import install_logging
install_logging()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
lazy import uvicorn

from animelab.core.config import IS_ANDROID, settings
from animelab import __version__
from animelab.core.progressive import ProgressiveAppLoader, ProgressiveRouteMiddleware
from animelab.i18n import current_request_lang, detect_client_language, match_supported_language

logger = logging.getLogger("animelab")

PROGRESSIVE_BOOT = getenv(
    "ANIMELAB_PROGRESSIVE_BOOT",
    "1" if IS_ANDROID else "0",
).lower() in ("1", "true", "yes")

progressive_loader: ProgressiveAppLoader


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting AnimeLab Python v%s (progressive=%s)...", __version__, PROGRESSIVE_BOOT)
    progressive_loader.mark_stage0_ready()
    if PROGRESSIVE_BOOT:
        progressive_loader.start_warmup()
    else:
        progressive_loader.initialize_core_services_eager()

    if not PROGRESSIVE_BOOT:
        import socket
        lan_ip = "127.0.0.1"
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                lan_ip = s.getsockname()[0]
        except Exception:
            pass
        logger.info("Application ready at http://localhost:%d and http://%s:%d (LAN / Mobile)", settings.PORT, lan_ip, settings.PORT)

    repair_task = None
    ext_updater_task = None
    if getenv("ANIMAN_STARTUP_REFRESH", "true").lower() not in ("false", "0", "no"):
        async def _safe_repair_extensions() -> None:
            try:
                await asyncio.sleep(2.0)
                from animelab.services.extensions.service import extension_service
                await extension_service.repair_empty_enabled_extensions()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.debug("Background extension repair skipped: %s", exc)

        async def _safe_auto_update_native_extensions() -> None:
            try:
                from animelab.services.sources.plugins import native_extension_updater
                await native_extension_updater.run_background_loop()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.debug("Background native extension updater stopped: %s", exc)

        repair_task = asyncio.create_task(_safe_repair_extensions())
        if not os.getenv("PYTEST_CURRENT_TEST"):
            ext_updater_task = asyncio.create_task(_safe_auto_update_native_extensions())
    yield

    logger.info("Stopping AnimeLab...")
    for bg_task in (repair_task, ext_updater_task):
        if bg_task is not None and not bg_task.done():
            bg_task.cancel()
            with suppress(BaseException):
                await bg_task
    await progressive_loader.shutdown()

app = FastAPI(
    title="AnimeLab",
    description="Anime Downloader - High performance anime streaming & downloads",
    version=__version__,
    lifespan=lifespan
)
progressive_loader = ProgressiveAppLoader(app, progressive=PROGRESSIVE_BOOT)

# Register ProgressiveRouteMiddleware first so CORS, security/CSRF, error
# contracts, TrustedHostMiddleware and AndroidSessionMiddleware stay outermost.
if PROGRESSIVE_BOOT:
    app.add_middleware(ProgressiveRouteMiddleware, loader=progressive_loader)

# Configuration CORS pour autoriser les clients frontend découplés (SPA Vite, mobile, LAN)
_cors_origins_env = getenv("ANIMAN_CORS_ORIGINS", "")
_allowed_origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8080",
    "http://127.0.0.1:8080",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]
if _cors_origins_env:
    for _o in _cors_origins_env.split(","):
        _clean_o = _o.strip()
        if _clean_o and _clean_o not in _allowed_origins:
            _allowed_origins.append(_clean_o)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins if "*" not in _allowed_origins else ["*"],
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Range", "Content-Length", "Accept-Ranges"],
)

@app.middleware("http")
async def i18n_middleware(request: Request, call_next):
    raw_query = request.query_params.get("lang")
    matched_query = match_supported_language(raw_query)
    lang = matched_query
    if not lang:
        lang = match_supported_language(request.cookies.get("animan_lang"))
    if not lang:
        lang = detect_client_language(request.headers.get("accept-language"))
    
    token = current_request_lang.set(lang)
    request.state.lang = lang
    try:
        response = await call_next(request)
    finally:
        current_request_lang.reset(token)

    path = request.url.path
    is_static_or_media = (
        path.startswith(("/static", "/assets", "/css", "/js", "/img", "/api/media"))
        or path in ("/favicon.ico", "/manifest.json", "/sw.js", "/offline.html")
    )
    if matched_query:
        response.set_cookie(key="animan_lang", value=lang, max_age=31536000, httponly=False, samesite="lax")
    elif not is_static_or_media and not request.cookies.get("animan_lang"):
        response.set_cookie(key="animan_lang", value=lang, max_age=31536000, httponly=False, samesite="lax")
    return response

def _csrf_rejection(request: Request, source_url: str | None, error: str) -> JSONResponse:
    # Only host names are logged: a Referer can carry a private path or token.
    try:
        from urllib.parse import urlsplit
        source_host = urlsplit(source_url or "").hostname or "unknown"
    except ValueError:
        source_host = "invalid"
    logger.warning(
        "CSRF blocked: %s for %s %s (page host=%s, server Host header=%s, sec-fetch-site=%s)",
        error, request.method, request.url.path, source_host,
        request.headers.get("host", ""), request.headers.get("sec-fetch-site", "absent"),
    )
    return JSONResponse(status_code=403, content={"error": error, "code": "csrf_rejected"})


@app.middleware("http")
async def security_headers_and_csrf_middleware(request: Request, call_next):
    if request.method in ("POST", "PUT", "DELETE", "PATCH"):
        origin = request.headers.get("origin")
        referer = request.headers.get("referer")
        source_url = origin or referer
        is_cors_allowed = False

        if origin:
            try:
                from urllib.parse import urlparse
                parsed_origin = urlparse(origin)
                o_host = (parsed_origin.hostname or "").lower()
                if o_host in ("localhost", "127.0.0.1", "0.0.0.0", "testserver"):
                    is_cors_allowed = True
                elif origin in _allowed_origins:
                    is_cors_allowed = True
            except Exception:
                pass

        sec_fetch_site = request.headers.get("sec-fetch-site", "").lower()
        if sec_fetch_site == "cross-site" and not is_cors_allowed:
            return _csrf_rejection(request, source_url, "Cross-site request blocked")

        if source_url and not is_cors_allowed:
            try:
                from urllib.parse import urlparse
                parsed_source = urlparse(source_url)
                source_host = (parsed_source.hostname or "").lower()
                request_host = (request.url.hostname or "").lower()
                allowed_hosts = {"localhost", "127.0.0.1", "0.0.0.0", "testserver", settings.HOST.lower(), request_host}
                if source_host and source_host not in allowed_hosts:
                    return _csrf_rejection(request, source_url, "Forbidden origin (CSRF blocked)")
            except Exception:
                return _csrf_rejection(request, source_url, "Invalid origin")

    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    return response

# Montage des fichiers statiques
static_dir = settings.STATIC_DIR
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
app.mount("/img", StaticFiles(directory=str(static_dir / "img")), name="img")

@app.get("/favicon.ico", include_in_schema=False)
async def get_favicon():
    return FileResponse(static_dir / "favicon.ico", media_type="image/x-icon")

# Points d'accès PWA (Progressive Web App)
@app.get("/manifest.json", include_in_schema=False)
async def get_manifest():
    return FileResponse(
        static_dir / "manifest.json",
        media_type="application/manifest+json",
        headers={"Cache-Control": "no-cache"},
    )

@app.get("/sw.js", include_in_schema=False)
async def get_service_worker():
    return FileResponse(
        static_dir / "sw.js",
        media_type="application/javascript",
        headers={
            "Service-Worker-Allowed": "/",
            "Cache-Control": "no-cache, no-store, must-revalidate",
        },
    )

@app.get("/offline.html", include_in_schema=False)
async def get_offline_page():
    return FileResponse(
        static_dir / "offline.html",
        media_type="text/html",
        headers={"Cache-Control": "public, max-age=86400"},
    )

# Enregistrement des routeurs
from animelab.routers.web import router as web_router
app.include_router(web_router)
from animelab.routers.diagnostics import router as diagnostics_router
app.include_router(diagnostics_router)
from animelab.routers.startup import router as startup_router
app.include_router(startup_router)
from animelab.routers.i18n import router as i18n_router
app.include_router(i18n_router)

@app.get("/api/engine/readiness", include_in_schema=False)
async def engine_readiness():
    return progressive_loader.readiness_snapshot()

from animelab.errors import ErrorContractMiddleware, install_error_handlers
install_error_handlers(app)
from animelab.api.contracts import install_contract_schema
install_contract_schema(app)
app.add_middleware(ErrorContractMiddleware)
# Validate Host before CSRF checks, CORS preflights and route handling.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.ALLOWED_HOSTS, www_redirect=False)

if not PROGRESSIVE_BOOT:
    progressive_loader.mount_all_eager()

lazy from animelab.services.network.http import source_http, VerificationRequired
lazy from animelab.services.network.verification.browser import browser_verification
lazy from animelab.services.downloads.manager import download_manager
lazy from animelab.services.sources.french_manga import scraping_service
lazy from animelab.services.sources.voiranime import voiranime_service
lazy from animelab.services.sources.animepahe import animepahe_service
lazy from animelab.services.library.watchdog import watchdog_service
lazy from animelab.routers.network import router as network_router
lazy from animelab.routers.anime import router as anime_router
lazy from animelab.routers.download import router as download_router
lazy from animelab.routers.library import router as library_router
lazy from animelab.routers.media import router as media_router
lazy from animelab.routers.extensions import router as extensions_router
lazy from animelab.routers.sources import router as sources_router
lazy from animelab.routers.subtitles import router as subtitles_router
lazy from animelab.routers.playback import router as playback_router
lazy from animelab.db.database import init_db

# Support SPA Vue 3 découplée (Mode hybride / production unifiée)
frontend_dist = Path(__file__).parent / "frontend" / "dist"
if (frontend_dist / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(frontend_dist / "assets")), name="spa_assets")

@app.get("/spa", include_in_schema=False)
@app.get("/spa/{full_path:path}", include_in_schema=False)
@app.get("/app", include_in_schema=False)
@app.get("/app/{full_path:path}", include_in_schema=False)
async def serve_spa_page():
    index_file = frontend_dist / "index.html"
    if index_file.exists():
        return FileResponse(
            index_file,
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
        )
    return JSONResponse(
        status_code=404,
        content={"error": "Build SPA non trouvé. Exécutez 'npm run build' dans frontend/."}
    )

_embedded_server = None

def start_embedded_server(host: str = "0.0.0.0", port: int = 8080, data_dir: str = None):
    """Point d'entrée pour les environnements embarqués (Android / Chaquopy, etc.)."""
    global _embedded_server
    import os
    from pathlib import Path
    if data_dir:
        update_environment(ANIMAN_DATA_DIR=str(data_dir))
        try:
            Path(data_dir, "db").mkdir(parents=True, exist_ok=True)
            Path(data_dir, "cache").mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
    logger.info("Démarrage du serveur embarqué AnimeLab sur %s:%d...", host, port)
    config = uvicorn.Config(
        app,
        host=host,
        port=port,
        log_level="info",
        loop="asyncio",
        timeout_keep_alive=30,
        timeout_graceful_shutdown=10,
    )
    _embedded_server = uvicorn.Server(config)
    _embedded_server.run()

def stop_embedded_server():
    """Arrête proprement le serveur embarqué Uvicorn."""
    global _embedded_server
    if _embedded_server is not None:
        _embedded_server.should_exit = True

if __name__ == "__main__":
    import os
    import argparse
    from animelab.core.browser_settings import add_browser_arguments, apply_browser_arguments
    parser = argparse.ArgumentParser(description='AnimeLab web server')
    add_browser_arguments(parser)
    apply_browser_arguments(parser.parse_args())
    reload_enabled = getenv("ANIMAN_RELOAD", "true").lower() in ("1", "true", "yes")
    bind_host = getenv("ANIMAN_HOST", settings.HOST)
    uvicorn.run(
        "run:app" if reload_enabled else app,
        host=bind_host,
        port=settings.PORT,
        log_level="info",
        reload=reload_enabled,
        reload_dirs=["animelab", "."] if reload_enabled else None,
        timeout_keep_alive=30,
        timeout_graceful_shutdown=10,
    )
