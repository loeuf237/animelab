"""Shared HLS master playlist parser and quality-aware variant selector."""

from dataclasses import dataclass
import re
from typing import Dict, List, Optional, Tuple
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

_ATTR_RE = re.compile(r'([A-Z0-9-]+)=("[^"]*"|[^,]*)')
_RES_RE = re.compile(r"(\d+)\s*x\s*(\d+)", re.IGNORECASE)
_QUALITY_NUM_RE = re.compile(r"(\d{3,4})\s*p?", re.IGNORECASE)

_QUALITY_ALIASES: frozendict[str, int] = frozendict({
    "4k": 2160,
    "uhd": 2160,
    "fhd": 1080,
    "fullhd": 1080,
    "hd": 720,
    "sd": 480,
})

_LOWEST_TOKENS = frozenset({"lowest", "min", "minimum", "eco", "smallest", "low"})
_HIGHEST_TOKENS = frozenset({"auto", "best", "highest", "max", "maximum", "source", "original"})


@dataclass(frozen=True)
class HlsVariant:
    url: str
    bandwidth: int = 0
    width: int = 0
    height: int = 0
    label: str = "HD"
    codecs: str = ""
    frame_rate: float = 0.0
    audio_group: str = ""


@dataclass(frozen=True)
class HlsAudioTrack:
    url: str
    lang: str = "und"
    label: str = "Audio"
    group_id: str = ""
    default: bool = False
    autoselect: bool = False


def resolve_hls_uri(base_url: str, uri: str) -> str:
    """Resolve a relative HLS URI against *base_url*, inheriting parent auth query params.

    Several HLS CDNs (e.g. Vidzy `/hls/.../master.m3u8?s=...&e=...`) sign the
    master playlist URL and expect every relative child playlist and segment on
    the same host to carry the same query parameters.
    """
    resolved = urljoin(base_url, uri)
    if not base_url or not uri:
        return resolved
    try:
        base_parts = urlparse(base_url)
        res_parts = urlparse(resolved)
        if (
            base_parts.query
            and not res_parts.query
            and base_parts.scheme == res_parts.scheme
            and (base_parts.hostname or "").lower() == (res_parts.hostname or "").lower()
            and base_parts.port == res_parts.port
        ):
            return urlunparse(res_parts._replace(query=base_parts.query))
        if (
            base_parts.query
            and res_parts.query
            and base_parts.scheme == res_parts.scheme
            and (base_parts.hostname or "").lower() == (res_parts.hostname or "").lower()
            and base_parts.port == res_parts.port
        ):
            existing_keys = {k for k, _ in parse_qsl(res_parts.query, keep_blank_values=True)}
            parent_params = [
                (k, v)
                for k, v in parse_qsl(base_parts.query, keep_blank_values=True)
                if k not in existing_keys and k in ("s", "e", "token", "sig", "expires", "exp", "hdnts")
            ]
            if parent_params:
                merged = parse_qsl(res_parts.query, keep_blank_values=True) + parent_params
                return urlunparse(res_parts._replace(query=urlencode(merged)))
    except Exception:
        pass
    return resolved


def _parse_attrs(line: str) -> Dict[str, str]:
    if ":" not in line:
        return {}
    return {k: v.strip('"') for k, v in _ATTR_RE.findall(line.split(":", 1)[1])}


def _derive_label(width: int, height: int, name: str, bandwidth: int) -> str:
    if height > 0:
        return f"{height}p"
    clean_name = name.strip()
    if clean_name:
        return clean_name
    if bandwidth >= 1_500_000:
        return "HD"
    if 0 < bandwidth < 900_000:
        return "SD"
    return "HD"


def parse_hls_master_full(
    text: str, master_url: str
) -> Tuple[List[HlsVariant], List[Dict[str, str]], List[HlsAudioTrack]]:
    """Parse an HLS master playlist into (variants, subtitles, audio_tracks)."""
    variants: List[HlsVariant] = []
    subtitles: List[Dict[str, str]] = []
    audio_tracks: List[HlsAudioTrack] = []
    lines = [line.strip() for line in (text or "").splitlines()]

    for index, line in enumerate(lines):
        if line.startswith("#EXT-X-MEDIA:"):
            attrs = _parse_attrs(line)
            media_type = attrs.get("TYPE")
            if media_type == "SUBTITLES" and attrs.get("URI"):
                subtitles.append({
                    "url": resolve_hls_uri(master_url, attrs["URI"]),
                    "label": attrs.get("NAME") or "Sous-titres",
                    "lang": attrs.get("LANGUAGE") or "und",
                    "default": attrs.get("DEFAULT") == "YES",
                })
            elif media_type == "AUDIO" and attrs.get("URI"):
                audio_tracks.append(
                    HlsAudioTrack(
                        url=resolve_hls_uri(master_url, attrs["URI"]),
                        lang=attrs.get("LANGUAGE") or "und",
                        label=attrs.get("NAME") or attrs.get("LANGUAGE") or "Audio",
                        group_id=attrs.get("GROUP-ID") or "",
                        default=attrs.get("DEFAULT") == "YES",
                        autoselect=attrs.get("AUTOSELECT") == "YES",
                    )
                )
        elif line.startswith("#EXT-X-STREAM-INF:"):
            attrs = _parse_attrs(line)
            uri = next((cand for cand in lines[index + 1:] if cand and not cand.startswith("#")), "")
            if not uri:
                continue
            bw_raw = attrs.get("BANDWIDTH") or attrs.get("AVERAGE-BANDWIDTH") or "0"
            try:
                bandwidth = int(float(bw_raw))
            except ValueError:
                bandwidth = 0
            width = 0
            height = 0
            res_match = _RES_RE.search(attrs.get("RESOLUTION", ""))
            if res_match:
                width = int(res_match.group(1))
                height = int(res_match.group(2))
            name = attrs.get("NAME") or ""
            # Also recover height if NAME is e.g. "720p" while RESOLUTION was omitted
            if height <= 0 and name:
                nm = _QUALITY_NUM_RE.search(name)
                if nm:
                    height = int(nm.group(1))
            try:
                fps = float(attrs.get("FRAME-RATE") or 0.0)
            except ValueError:
                fps = 0.0
            label = _derive_label(width, height, name, bandwidth)
            variants.append(
                HlsVariant(
                    url=resolve_hls_uri(master_url, uri),
                    bandwidth=bandwidth,
                    width=width,
                    height=height,
                    label=label,
                    codecs=attrs.get("CODECS") or "",
                    frame_rate=fps,
                    audio_group=attrs.get("AUDIO") or "",
                )
            )

    variants.sort(key=lambda v: (v.height, v.bandwidth), reverse=True)
    return variants, subtitles, audio_tracks


def parse_hls_master(text: str, master_url: str) -> Tuple[List[HlsVariant], List[Dict[str, str]]]:
    """Parse an HLS master playlist into sorted variants (best first) and subtitle tracks."""
    variants, subtitles, _audio = parse_hls_master_full(text, master_url)
    return variants, subtitles


def variants_to_quality_map(variants: List[HlsVariant]) -> Dict[str, str]:
    """Build an ordered quality-label -> variant URL map (highest quality first)."""
    sorted_variants = sorted(variants, key=lambda v: (v.height, v.bandwidth), reverse=True)
    mapping: Dict[str, str] = {}
    for variant in sorted_variants:
        if variant.label not in mapping:
            mapping[variant.label] = variant.url
    return mapping


def _target_height(preferred_quality: str) -> Optional[int]:
    token = preferred_quality.strip().lower()
    if token in _QUALITY_ALIASES:
        return _QUALITY_ALIASES[token]
    m = _QUALITY_NUM_RE.search(token)
    if m:
        val = int(m.group(1))
        if 144 <= val <= 4320:
            return val
    return None


def select_hls_variant(
    variants: List[HlsVariant],
    preferred_quality: Optional[str] = None,
    strategy: str = "highest",
) -> Optional[HlsVariant]:
    """Select the best matching HLS variant for *preferred_quality* (or *strategy*)."""
    if not variants:
        return None

    sorted_desc = sorted(variants, key=lambda v: (v.height, v.bandwidth), reverse=True)
    token = (preferred_quality or "").strip().lower()

    if not token or token in _HIGHEST_TOKENS:
        if strategy == "lowest":
            return sorted_desc[-1]
        return sorted_desc[0]

    if token in _LOWEST_TOKENS:
        return sorted_desc[-1]

    # 1. Exact case-insensitive label match (already sorted by highest bandwidth)
    for variant in sorted_desc:
        if variant.label.lower() == token:
            return variant

    # 2. Numeric resolution / alias match
    target_h = _target_height(token)
    if target_h is not None:
        exact_h = [v for v in sorted_desc if v.height == target_h]
        if exact_h:
            return exact_h[0]

        with_height = [v for v in sorted_desc if v.height > 0]
        if with_height:
            lower_or_eq = [v for v in with_height if v.height <= target_h]
            if lower_or_eq:
                return max(lower_or_eq, key=lambda v: (v.height, v.bandwidth))
            return min(with_height, key=lambda v: (v.height, -v.bandwidth))

        # Variants have bandwidth only (height == 0)
        if target_h >= 720 or token == "hd":
            return sorted_desc[0]
        if target_h <= 480 or token == "sd":
            return sorted_desc[-1]

    # 3. Respect strategy fallback if label was unrecognised (e.g. legacy generic "HD")
    if strategy == "lowest":
        return sorted_desc[-1]
    return sorted_desc[0]
