import asyncio

from animelab.api_contracts import ContractRoute
from animelab.i18n import (
    CONTRIBUTE_URL,
    DEFAULT_LANGUAGE,
    LOCALE_METADATA,
    SUPPORTED_LANGUAGES,
    current_lang,
    match_supported_language,
    translator,
)
from animelab.services.i18n_service import i18n_service
from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import JSONResponse

router = APIRouter(route_class=ContractRoute, tags=["i18n"])


@router.get("/api/i18n")
async def get_translations(lang: str = Query(None)):
    """Retourne le catalogue de traductions et les métadonnées des langues pour le frontend."""
    resolved = match_supported_language(lang) or current_lang()
    stats = await asyncio.to_thread(translator.completion_stats)
    languages_payload = [
        LOCALE_METADATA[code].to_api_dict(completion=int(stats.get(code, {}).get("percent", 100)))
        for code in SUPPORTED_LANGUAGES
        if code in LOCALE_METADATA
    ]
    return {
        "language": resolved,
        "supported": list(SUPPORTED_LANGUAGES),
        "contributeUrl": CONTRIBUTE_URL,
        "languages": languages_payload,
        "translations": i18n_service.get_catalog(resolved),
        "all": i18n_service.get_all_catalogs(),
    }


@router.post("/api/i18n/set-language")
async def set_language(request: Request, response: Response):
    """Définit la langue active de l'utilisateur via cookie."""
    try:
        data = await request.json()
    except Exception:
        data = {}
    raw_lang = data.get("language", DEFAULT_LANGUAGE)
    resolved = match_supported_language(raw_lang if isinstance(raw_lang, str) else None)
    if not resolved:
        return JSONResponse(status_code=400, content={"success": False, "error": f"Unsupported language '{raw_lang}'"})

    res = JSONResponse(content={"success": True, "language": resolved})
    res.set_cookie(key="animan_lang", value=resolved, max_age=31536000, httponly=False, samesite="lax")
    return res
