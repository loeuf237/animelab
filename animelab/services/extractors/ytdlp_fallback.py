import asyncio
import http.cookiejar
import io
import logging
import re
import shutil
from typing import Any, Optional
from urllib.parse import parse_qs, urlparse

from animelab.services.extractors.base import BaseVideoExtractor, ExtractorResult, resolve_effective_user_agent
from animelab.services.network.http import VerificationRequired, source_http

logger = logging.getLogger(__name__)

_YOUTUBE_DOMAINS = (
    "youtube.com",
    "youtu.be",
    "youtube-nocookie.com",
)
_YOUTUBE_AUTH_COOKIE_NAMES = frozenset({
    "SAPISID",
    "__Secure-3PAPISID",
    "__Secure-1PAPISID",
    "SID",
    "HSID",
    "SSID",
    "LOGIN_INFO",
})
_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_HEIGHT_RE = re.compile(r"(\d{3,4})\s*p?", re.IGNORECASE)
_STANDARD_HEIGHTS = (2160, 1440, 1080, 720, 480, 360, 240, 144)
_SUBTITLE_EXT_PRIORITY = {"vtt": 3, "srt": 2, "ass": 1}


class _YtdlQuietLogger:
    def debug(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass


def _is_youtube_url(url: str) -> bool:
    if not url:
        return False
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        return False
    return bool(host) and any(host == d or host.endswith("." + d) for d in _YOUTUBE_DOMAINS)


def _canonical_youtube_url(url: str) -> str:
    raw = (url or "").split("#", 1)[0].strip()
    if not raw or not _is_youtube_url(raw):
        return raw
    try:
        parsed = urlparse(raw)
        host = (parsed.hostname or "").lower()
        path = parsed.path or ""
        if host == "youtu.be":
            vid = path.strip("/").split("/", 1)[0]
            if _VIDEO_ID_RE.match(vid):
                return f"https://www.youtube.com/watch?v={vid}"
        if "youtube.com" in host or "youtube-nocookie.com" in host:
            if path.startswith(("/shorts/", "/live/", "/embed/", "/v/")):
                parts = [p for p in path.split("/") if p]
                if len(parts) >= 2 and _VIDEO_ID_RE.match(parts[1]):
                    return f"https://www.youtube.com/watch?v={parts[1]}"
            if path == "/watch":
                vid = (parse_qs(parsed.query).get("v") or [""])[0]
                if _VIDEO_ID_RE.match(vid):
                    return f"https://www.youtube.com/watch?v={vid}"
    except Exception:
        pass
    return raw


def _is_no_formats_error(msg: str) -> bool:
    norm = (msg or "").lower()
    return "no video formats found" in norm or "requested format is not available" in norm


def _is_bot_check_error(msg: str) -> bool:
    norm = (msg or "").replace("\u2019", "'").replace("\u2018", "'").lower()
    return (
        "sign in to confirm" in norm
        or "confirm you're not a bot" in norm
        or "not a bot" in norm
        or "login_required" in norm
    )


def _has_youtube_auth_cookies(jar: http.cookiejar.CookieJar | None) -> bool:
    if jar is None:
        return False
    return any(cookie.name in _YOUTUBE_AUTH_COOKIE_NAMES for cookie in jar)


def _detect_js_runtimes() -> dict[str, dict[str, str]]:
    for rt in ("deno", "node", "bun", "quickjs"):
        if shutil.which(rt):
            return {rt: {}}
    return {}


def _active_proxy_url() -> str | None:
    try:
        from animelab.services.network.proxy import proxy_service

        if hasattr(proxy_service, "get_active_proxy"):
            val = proxy_service.get_active_proxy()
            if val:
                return str(val)
        cfg = getattr(proxy_service, "get_proxy_settings", None)
        if callable(cfg):
            info = cfg() or {}
            if info.get("enabled") and info.get("customUrl"):
                return str(info["customUrl"])
    except Exception:
        pass
    return None


def _export_session_cookies(target_url: str) -> http.cookiejar.CookieJar | None:
    try:
        jar = http.cookiejar.CookieJar()
        seen: set[tuple[str, str, str]] = set()
        urls = [target_url]
        if _is_youtube_url(target_url):
            urls.extend(["https://www.youtube.com/", "https://youtube.com/"])
        for u in urls:
            state = source_http.state(u)
            with state.condition:
                for cookie in state.cookies:
                    key = (cookie.domain or "", cookie.path or "/", cookie.name or "")
                    if key in seen:
                        continue
                    seen.add(key)
                    jar.set_cookie(cookie)
        return jar if len(jar) > 0 else None
    except Exception:
        return None


def _parse_preferred_height(preferred_quality: str | None) -> int | None:
    if not preferred_quality:
        return None
    q = preferred_quality.strip().lower()
    mapping = {
        "4k": 2160, "uhd": 2160, "2160": 2160, "2160p": 2160,
        "2k": 1440, "qhd": 1440, "1440": 1440, "1440p": 1440,
        "fhd": 1080, "fullhd": 1080, "full hd": 1080, "1080": 1080, "1080p": 1080,
        "hd": 720, "720": 720, "720p": 720,
        "sd": 480, "480": 480, "480p": 480,
        "360": 360, "360p": 360,
        "240": 240, "240p": 240,
        "144": 144, "144p": 144,
    }
    if q in mapping:
        return mapping[q]
    m = _HEIGHT_RE.search(q)
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            return None
    return None


def _format_score(fmt: dict[str, Any]) -> tuple[int, int, int, float]:
    proto = str(fmt.get("protocol") or "").lower()
    is_direct_http = 1 if proto in ("http", "https") else 0
    ext = str(fmt.get("ext") or "").lower()
    vcodec = str(fmt.get("vcodec") or "").lower()
    codec_rank = 3 if vcodec.startswith("avc1") else (2 if ext == "mp4" else (1 if vcodec.startswith("vp9") else 0))
    tbr = float(fmt.get("tbr") or fmt.get("vbr") or 0.0)
    return (is_direct_http, 1 if ext == "mp4" else 0, codec_rank, tbr)


def _best_audio_format(formats: list[dict[str, Any]], video_ext: str = "mp4") -> dict[str, Any] | None:
    audio_candidates = [
        f for f in formats
        if isinstance(f, dict)
        and f.get("url")
        and f.get("vcodec") == "none"
        and f.get("acodec") not in (None, "none")
    ]
    if not audio_candidates:
        return None

    def _audio_score(f: dict[str, Any]) -> tuple[int, int, float]:
        ext = str(f.get("ext") or "").lower()
        acodec = str(f.get("acodec") or "").lower()
        if video_ext == "mp4":
            container_match = 2 if ext == "m4a" or acodec.startswith("mp4a") else (1 if ext == "webm" else 0)
        else:
            container_match = 2 if ext == "webm" or acodec.startswith("opus") else (1 if ext == "m4a" else 0)
        lang_pref = int(f.get("language_preference") or 0)
        abr = float(f.get("abr") or f.get("tbr") or 0.0)
        return (lang_pref, container_match, abr)

    return max(audio_candidates, key=_audio_score)


def _select_youtube_video_format(
    formats: list[dict[str, Any]],
    preferred_quality: str | None,
) -> tuple[dict[str, Any] | None, str, dict[str, str]]:
    by_label: dict[str, dict[str, Any]] = {}
    for fmt in formats:
        if not isinstance(fmt, dict) or not fmt.get("url") or fmt.get("vcodec") == "none":
            continue
        proto = str(fmt.get("protocol") or "").lower()
        if "mhtml" in proto or str(fmt.get("ext") or "").lower() == "mhtml":
            continue
        height = fmt.get("height")
        if not isinstance(height, int) or height <= 0:
            continue
        snapped = next((h for h in _STANDARD_HEIGHTS if abs(height - h) <= 16), height)
        label = f"{snapped}p"
        prev = by_label.get(label)
        if prev is None or _format_score(fmt) > _format_score(prev):
            by_label[label] = fmt

    if not by_label:
        return None, "HD", {}

    ordered = sorted(
        by_label.items(),
        key=lambda item: int(re.sub(r"\D", "", item[0]) or 0),
        reverse=True,
    )
    ordered_map = dict(ordered)
    qualities = {label: str(fmt["url"]) for label, fmt in ordered}

    target_height = _parse_preferred_height(preferred_quality)
    if target_height is not None:
        exact = f"{target_height}p"
        if exact in ordered_map:
            selected_label = exact
        else:
            candidates = [(int(re.sub(r"\D", "", lbl) or 0), lbl) for lbl in ordered_map]
            below = [c for c in candidates if c[0] <= target_height]
            selected_label = max(below)[1] if below else min(candidates)[1]
    elif (preferred_quality or "").strip().lower() == "worst":
        selected_label = list(ordered_map.keys())[-1]
    else:
        selected_label = "1080p" if "1080p" in ordered_map else next(iter(ordered_map.keys()))

    return ordered_map[selected_label], selected_label, qualities


def _has_playable_video(info: dict[str, Any] | None) -> bool:
    if not isinstance(info, dict):
        return False
    if info.get("url"):
        return True
    if any(
        isinstance(f, dict) and f.get("url") and f.get("vcodec") != "none"
        for f in (info.get("requested_formats") or [])
    ):
        return True
    return any(
        isinstance(f, dict)
        and f.get("url")
        and f.get("vcodec") != "none"
        and "mhtml" not in str(f.get("protocol") or "").lower()
        for f in (info.get("formats") or [])
    )


def _extract_subtitles(
    info: dict[str, Any],
    base_headers: dict[str, str],
    *,
    filter_youtube: bool,
) -> list[dict[str, Any]]:
    subtitles: list[dict[str, Any]] = []
    seen: set[tuple[str, bool, str]] = set()
    for key, automatic in (("subtitles", False), ("automatic_captions", True)):
        for lang, tracks in (info.get(key) or {}).items():
            if not isinstance(tracks, list) or not tracks:
                continue
            if filter_youtube:
                usable = [
                    t for t in tracks
                    if isinstance(t, dict)
                    and t.get("url")
                    and str(t.get("ext") or "").lower() in _SUBTITLE_EXT_PRIORITY
                ]
                if not usable:
                    continue
                chosen = max(
                    usable,
                    key=lambda t: _SUBTITLE_EXT_PRIORITY.get(str(t.get("ext") or "").lower(), -1),
                )
                ext = str(chosen.get("ext") or "vtt").lower()
                dedup_key = (str(lang).lower(), automatic, ext)
                if dedup_key in seen:
                    continue
                seen.add(dedup_key)
                label = str(chosen.get("name") or lang)
                if automatic and "auto" not in label.lower():
                    label = f"{label} (auto)"
                subtitles.append(
                    dict(
                        url=chosen["url"],
                        lang=lang,
                        label=label,
                        format=ext,
                        automatic=automatic,
                        provenance="yt-dlp",
                        headers={**base_headers, **(chosen.get("http_headers") or {})},
                    )
                )
            else:
                for track in tracks:
                    if isinstance(track, dict) and track.get("url"):
                        subtitles.append(
                            dict(
                                url=track["url"],
                                lang=lang,
                                label=track.get("name") or lang,
                                format=track.get("ext", ""),
                                automatic=automatic,
                                provenance="yt-dlp",
                                headers={**base_headers, **(track.get("http_headers") or {})},
                            )
                        )
    return subtitles


class YtDlpFallbackExtractor(BaseVideoExtractor):
    name = "yt-dlp"
    domains = []

    def matches(self, url: str) -> bool:
        # Utilisé explicitement comme repli par le registre
        return False

    async def extract(
        self,
        url: str,
        referer: Optional[str] = None,
        preferred_quality: Optional[str] = None,
    ) -> Optional[ExtractorResult]:
        is_youtube = _is_youtube_url(url)
        target_url = _canonical_youtube_url(url) if is_youtube else url
        effective_referer = referer or ("https://www.youtube.com/" if is_youtube else None)

        try:
            import yt_dlp
            from yt_dlp.networking.common import Response as YtdlResponse
            from yt_dlp.networking.exceptions import HTTPError

            def shared_urlopen(request):
                target = request if isinstance(request, str) else getattr(request, "url", None) or request.full_url
                method = getattr(request, "method", None) or (
                    request.get_method() if hasattr(request, "get_method") else "GET"
                )
                headers = dict(getattr(request, "headers", {}) or {})
                if effective_referer:
                    headers.setdefault("Referer", effective_referer)
                response = source_http.request(
                    method,
                    target,
                    headers=headers,
                    data=getattr(request, "data", None),
                )
                result = YtdlResponse(
                    io.BytesIO(response.content),
                    str(response.url),
                    dict(response.headers),
                    status=response.status_code,
                )
                if response.status_code >= 400:
                    raise HTTPError(result)
                return result

            js_runtimes = _detect_js_runtimes() if is_youtube else {}
            proxy_url = _active_proxy_url()
            session_cookies = _export_session_cookies(target_url)
            has_yt_auth = is_youtube and _has_youtube_auth_cookies(session_cookies)

            def _run_ydl(
                *,
                use_cookies: bool,
                player_clients: list[str] | None = None,
            ) -> dict[str, Any] | None:
                ydl_opts: dict[str, Any] = {
                    "quiet": True,
                    "no_warnings": True,
                    "skip_download": True,
                    "noplaylist": True,
                    "socket_timeout": 15,
                    "logger": _YtdlQuietLogger(),
                }
                if effective_referer:
                    ydl_opts["http_headers"] = {"Referer": effective_referer}
                if js_runtimes:
                    ydl_opts["js_runtimes"] = js_runtimes
                    ydl_opts["remote_components"] = {"ejs:github"}
                if proxy_url:
                    ydl_opts["proxy"] = proxy_url
                if player_clients:
                    ydl_opts["extractor_args"] = {"youtube": {"player_client": player_clients}}

                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    cookiejar = getattr(ydl, "cookiejar", None)
                    if use_cookies and session_cookies is not None and cookiejar is not None:
                        for cookie in session_cookies:
                            try:
                                cookiejar.set_cookie(cookie)
                            except Exception:
                                pass
                    # Preserve AnimeLab's source_http sessions & challenge detection for
                    # generic/non-YouTube sites; on YouTube let yt-dlp manage InnerTube
                    # client User-Agents and SAPISIDHASH headers cleanly.
                    if not is_youtube:
                        ydl.urlopen = shared_urlopen
                    return ydl.extract_info(target_url, download=False)

            def _extract_sync() -> dict[str, Any] | None:
                if not is_youtube:
                    return _run_ydl(use_cookies=session_cookies is not None)

                # On YouTube, yt-dlp disables cookie-free mobile clients (visionos,
                # android_sdkless, android_vr) whenever cookies are loaded in cookiejar.
                # Without a JS runtime (e.g. Android), web clients with cookies fail with
                # "No video formats found!", so try cookie-free clients first when no JS
                # runtime is present; only send cookies when genuine auth cookies exist.
                attempts: list[tuple[bool, list[str] | None]] = []
                if js_runtimes and has_yt_auth:
                    attempts.append((True, None))
                    attempts.append((False, None))
                    attempts.append((False, ["android_sdkless"]))
                    attempts.append((False, ["android_vr"]))
                else:
                    attempts.append((False, None))
                    attempts.append((False, ["android_sdkless"]))
                    attempts.append((False, ["android_vr"]))
                    if has_yt_auth:
                        attempts.append((True, None))

                saw_bot_check = False
                saw_no_formats = False
                last_exc: Exception | None = None
                for use_cookies, clients in attempts:
                    try:
                        candidate = _run_ydl(use_cookies=use_cookies, player_clients=clients)
                        if _has_playable_video(candidate):
                            return candidate
                        saw_no_formats = True
                    except VerificationRequired:
                        raise
                    except Exception as exc:
                        last_exc = exc
                        msg = str(exc)
                        if _is_bot_check_error(msg):
                            saw_bot_check = True
                        elif _is_no_formats_error(msg):
                            saw_no_formats = True
                        else:
                            # Non-recoverable / video-specific error (private, removed, etc.)
                            # still allows trying the next client if available.
                            pass

                if saw_bot_check or (not has_yt_auth and saw_no_formats):
                    raise VerificationRequired(target_url) from last_exc
                if last_exc is not None:
                    raise last_exc
                return None

            info = await asyncio.to_thread(_extract_sync)
            if not info or not isinstance(info, dict):
                return None

            formats: list[dict[str, Any]] = [
                f for f in (info.get("formats") or []) if isinstance(f, dict) and f.get("url")
            ]
            requested = info.get("requested_formats") or []
            selected: dict[str, Any] = info
            selected_quality = "HD"
            qualities: dict[str, str] = {}

            if is_youtube and formats:
                yt_selected, yt_label, yt_qualities = _select_youtube_video_format(formats, preferred_quality)
                if yt_selected is not None:
                    selected = yt_selected
                    selected_quality = yt_label
                    qualities = yt_qualities

            if selected is info:
                video_formats = [f for f in requested if isinstance(f, dict) and f.get("vcodec") != "none" and f.get("url")]
                if video_formats:
                    selected = video_formats[0]

            direct = selected.get("url")
            if not direct and formats:
                valid_fmts = [f for f in formats if f.get("url") and f.get("vcodec") != "none"]
                if valid_fmts:
                    selected = valid_fmts[-1]
                    direct = selected["url"]

            if not direct:
                return None

            sz = (
                selected.get("filesize")
                or selected.get("filesize_approx")
                or info.get("filesize")
                or info.get("filesize_approx")
                or -1
            )
            extractor_name = info.get("extractor", "yt-dlp")
            if extractor_name == "generic":
                ext = str(selected.get("ext") or "").lower()
                direct_clean = direct.split("#")[0].rstrip("/")
                url_clean = target_url.split("#")[0].rstrip("/")
                from animelab.services.extractors import extractor_registry

                if (
                    ext in ("html", "htm", "php", "txt", "unknown_video")
                    or direct_clean == url_clean
                    or extractor_registry.is_known_embed(direct)
                ):
                    return None

            headers = {"User-Agent": resolve_effective_user_agent(target_url)}
            if effective_referer:
                headers["Referer"] = effective_referer
            headers.update(info.get("http_headers") or {})
            headers.update(selected.get("http_headers") or {})

            subtitles = _extract_subtitles(
                info,
                headers,
                filter_youtube=is_youtube or str(extractor_name).lower().startswith("youtube"),
            )

            audio: list[dict[str, Any]] = []
            requirements: list[str] = []
            video_only = selected.get("acodec") in (None, "none")
            if is_youtube and formats and video_only:
                best_audio = _best_audio_format(formats, video_ext=str(selected.get("ext") or "mp4").lower())
                if best_audio and best_audio.get("url"):
                    audio_size = int(best_audio.get("filesize") or best_audio.get("filesize_approx") or 0)
                    if sz and sz > 0 and audio_size > 0:
                        sz = int(sz) + audio_size
                    audio.append(
                        dict(
                            url=best_audio["url"],
                            lang=best_audio.get("language") or "und",
                            label=best_audio.get("format_note") or best_audio.get("format_id") or "Audio",
                            format=best_audio.get("ext", "m4a"),
                            required=True,
                            headers={**headers, **(best_audio.get("http_headers") or {})},
                            provenance="yt-dlp",
                        )
                    )
                    requirements.append("separate_audio")
                else:
                    # Avoid returning a silent video-only stream when a progressive format exists.
                    progressive = [
                        f for f in formats
                        if f.get("url")
                        and f.get("vcodec") != "none"
                        and f.get("acodec") not in (None, "none")
                        and "mhtml" not in str(f.get("protocol") or "").lower()
                    ]
                    if progressive:
                        selected = max(progressive, key=lambda f: (int(f.get("height") or 0), _format_score(f)))
                        direct = str(selected["url"])
                        sz = selected.get("filesize") or selected.get("filesize_approx") or -1
                        headers.update(selected.get("http_headers") or {})
            else:
                audio = [
                    dict(
                        url=f["url"],
                        lang=f.get("language") or "und",
                        label=f.get("format_note") or f.get("format_id") or "Audio",
                        format=f.get("ext", ""),
                        required=True,
                        headers={**headers, **(f.get("http_headers") or {})},
                        provenance="yt-dlp",
                    )
                    for f in requested
                    if isinstance(f, dict) and f.get("url") and f.get("vcodec") == "none"
                ]
                if selected.get("acodec") == "none":
                    requirements.append("separate_audio")

            return ExtractorResult(
                video_url=direct,
                server_name=extractor_name,
                quality=selected_quality,
                qualities=qualities or {selected_quality: direct},
                headers=headers,
                size=sz if sz and sz > 0 else -1,
                subtitles=subtitles,
                audio_tracks=audio,
                requirements=requirements,
            )
        except VerificationRequired:
            raise
        except Exception as e:
            if is_youtube and _is_bot_check_error(str(e)):
                logger.warning("YouTube sign-in / verification required for %s", target_url)
                raise VerificationRequired(target_url) from e
            logger.debug("Extraction yt-dlp échouée pour %s: %s", target_url, e)
            return None
