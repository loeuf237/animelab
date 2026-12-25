import io
import logging
import re
import struct
import zipfile
from animelab.services.extensions.recipes.plans import source_key, compile_operations
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any

logger = logging.getLogger("animelab.dex_parser")


from animelab.errors import RecipeVersionError


@dataclass
class SourceRecipe:
    """Recette de scraping extraite depuis le bytecode Dalvik d'une extension Aniyomi."""
    schema_version: int = 1
    name: str = ""
    pkg: str = ""
    base_url: str = ""
    lang: str = "all"
    supports_latest: bool = True
    multi_tags: bool = False
    multisrc_theme: str = ""

    # Sélecteurs CSS
    popular_selector: str = ""
    popular_next_selector: str = ""
    latest_selector: str = ""
    latest_next_selector: str = ""
    search_selector: str = ""
    search_next_selector: str = ""
    episode_list_selector: str = ""

    # Routes & Requêtes
    popular_request_path: str = ""
    latest_request_path: str = ""
    search_request_path: str = ""
    search_query_param: str = "s"  # ex: 's', 'keyword', 'story', 'q'
    search_method: str = "GET"     # 'GET' ou 'POST'
    search_post_params: Dict[str, str] = field(default_factory=dict)

    # Filtres, Tags, Tris & Recettes propres à la source (AnimeFilterList)
    tag_request_path: str = ""
    tag_param: str = ""
    order_param: str = ""
    filter_tags: Dict[str, str] = field(default_factory=dict)
    filter_orders: Dict[str, str] = field(default_factory=dict)
    filter_groups: List[Dict[str, Any]] = field(default_factory=list)
    custom_feeds: List[Dict[str, str]] = field(default_factory=list)

    # Extraction d'éléments
    item_title_selector: str = ""
    item_link_selector: str = ""
    item_thumb_selector: str = ""

    # Détails & streaming
    details_title_selector: str = ""
    details_synopsis_selector: str = ""
    details_genre_selector: str = ""
    details_status_selector: str = ""
    details_thumb_selector: str = ""

    # Épisodes & Lecteurs
    episode_link_selector: str = ""
    episode_name_selector: str = ""
    video_iframe_regex: str = r'<iframe[^>]*\ssrc=["\']([^"\']+)["\']'
    raw_strings: List[str] = field(default_factory=list)
    runtime: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SourceRecipe":
        if not isinstance(data, dict) or type(data.get("schema_version", 1)) is not int or data.get("schema_version", 1) not in (1, 2):
            raise RecipeVersionError("Unsupported recipe schema version")
        cleaned = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        cleaned["schema_version"] = 1
        return cls(**cleaned)


def _is_valid_base_url(candidate: str) -> bool:
    if not candidate or not (candidate.startswith("https://") or candidate.startswith("http://")):
        return False
    stripped = candidate.rstrip("/")
    if stripped in ("https:", "http:", "https", "http"):
        return False
    skip_markers = (
        "schemas.android.com",
        "w3.org",
        "github.com",
        "githubusercontent.com",
        "ddos-guard.net",
        "cloudflare.com",
        "fonts.googleapis.com",
        "fonts.gstatic.com",
        "cdnjs.cloudflare.com",
        "cdn.jsdelivr.net",
        "unpkg.com",
        "127.0.0.1",
        "localhost",
    )
    if any(m in stripped.lower() for m in skip_markers):
        return False
    without_scheme = stripped.split("://", 1)[-1]
    path_and_query = without_scheme.split("/", 1)[1] if "/" in without_scheme else ""
    if "?" in without_scheme or path_and_query.lower().endswith((".js", ".css", ".php", ".json")):
        return False
    host_part = without_scheme.split("/", 1)[0].split(":", 1)[0]
    parts = host_part.split(".")
    return len(parts) >= 2 and all(len(p) >= 1 and not p.startswith("-") for p in parts[:-1]) and len(parts[-1]) >= 2


def _has_balanced_braces(text: str) -> bool:
    return text.count("{") == text.count("}")


def _is_usable_path_fragment(candidate: str) -> bool:
    s = candidate.strip()
    if not s or s in ("&", "?", "/#", "/"):
        return False
    if "://" in s or "{{" in s or not _has_balanced_braces(s):
        return False
    if any(ch.isspace() for ch in s):
        return False
    return True


def _reconstruct_request_path(m_strs: List[str]) -> str:
    """Reconstruit fidèlement le chemin HTTP à partir des constantes de popularAnimeRequest / latestUpdatesRequest."""
    raw_paths = [
        s.strip() for s in m_strs
        if isinstance(s, str) and (
            s.startswith("/") or s.startswith("?") or s.startswith("&")
            or "page=" in s or "m_orderby=" in s or "status=" in s
        )
    ]
    if not raw_paths:
        return ""
    paths = [p for p in raw_paths if (p == "/" or _is_usable_path_fragment(p)) and not p.startswith("&")]
    amp_extras = [p for p in raw_paths if p.startswith("&") and len(p) > 1 and _is_usable_path_fragment(p) and not p.endswith("=")]
    if not paths:
        return ""

    # Cas multi-fragments avec numéro de page intercalé : ex ['/filter-advance/page/', '/'] ou ['/page/', '/?m_orderby=views']
    if len(paths) >= 2 and paths[0].endswith("/page/"):
        suffix = paths[1]
        if suffix == "/":
            return f"{paths[0]}1/"
        if suffix.startswith("/?") or suffix.startswith("?"):
            q = suffix.lstrip("/")
            return f"{paths[0]}1/{q}"
        if suffix.startswith("/"):
            return f"{paths[0]}1{suffix}"

    # Complétion des fragments de pagination en queue d'URL (ex: ?p=, &p=, /sayfa-, /page-, ?offset=)
    for p in paths:
        if p.endswith(("?page=", "&page=", "?p=", "&p=", "/sayfa-", "/page-")):
            res = p + "1"
            for extra in amp_extras:
                if extra not in res:
                    res += extra
            return res
        if p.endswith(("?offset=", "&offset=")):
            return p + "0"

    # Choisir le fragment le plus informatif (jamais un fragment commençant par '&' ni un '/' nu)
    non_root = [p for p in paths if p not in ("/", "/#", "?")]
    if non_root:
        best = non_root[0]
        if best.endswith(("/page/", "/p/")):
            best = best + "1/"
        elif best.endswith(("/new/", "/best/")):
            best = best + "{page}"
        elif best.endswith(("?page=", "&page=", "?p=", "&p=", "/sayfa-", "/page-")):
            best = best + "1"
        elif best.endswith(("?offset=", "&offset=")):
            best = best + "0"
        if "?" in best:
            for extra in amp_extras:
                if extra not in best:
                    best += extra
        return best
    return "/"


_HTML_TAGS = frozenset({
    "a", "article", "aside", "body", "dd", "div", "dl", "dt", "figcaption", "figure",
    "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "img", "input",
    "li", "main", "nav", "ol", "option", "p", "section", "select", "span", "table",
    "tbody", "td", "th", "thead", "tr", "ul", "video", "source",
})
_DETAIL_ONLY_MARKERS = (
    ".entry-content[itemprop=description]",
    "div.entry-content > p",
    "div.info-content",
    "div.right ul.data",
    "div.videocontent",
)


def _sync_search_and_latest_selectors(recipe: "SourceRecipe") -> None:
    if not recipe.search_selector and recipe.popular_selector:
        recipe.search_selector = recipe.popular_selector
    if not recipe.latest_selector and recipe.popular_selector:
        recipe.latest_selector = recipe.popular_selector
    if recipe.popular_selector and recipe.search_selector.startswith(recipe.popular_selector + ","):
        extra_parts = [p.strip() for p in recipe.search_selector[len(recipe.popular_selector) + 1:].split(",") if p.strip()]
        child_markers = {recipe.item_title_selector.strip(), recipe.item_thumb_selector.strip(), recipe.item_link_selector.strip()}
        if extra_parts and all(
            p in child_markers or any(tok in p.lower() for tok in ("thumb-inside", "thumb-under", " img", "p.title"))
            for p in extra_parts
        ):
            recipe.search_selector = recipe.popular_selector


def _is_valid_css_selector_part(part: str) -> bool:
    import soupsieve

    s = part.strip().rstrip(",; ").strip()
    if not s or s in ("#", ".", ">", "*", "uwu"):
        return False
    if s.startswith("api:"):
        return True
    if s.count('"') % 2 or s.count("'") % 2 or s.count("[") != s.count("]") or s.count("(") != s.count(")"):
        return False
    if re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]*", s) and s.lower() not in _HTML_TAGS:
        return False
    translated = re.sub(r":containsOwn\(", ":-soup-contains-own(", s, flags=re.IGNORECASE)
    translated = re.sub(r":contains\(", ":-soup-contains(", translated, flags=re.IGNORECASE)
    translated = re.sub(r":matches(?:Own)?\([^)]*\)", "", translated, flags=re.IGNORECASE).strip()
    if not translated:
        return False
    try:
        soupsieve.compile(translated)
        return True
    except Exception:
        return False


def _sanitize_selector(raw: str, *, exclude_detail_only: bool = False) -> str:
    if not raw:
        return ""
    if raw.strip().startswith("api:"):
        return raw.strip()
    valid: list[str] = []
    for part in raw.split(","):
        cleaned = part.strip()
        if not cleaned:
            continue
        if exclude_detail_only and cleaned in _DETAIL_ONLY_MARKERS:
            continue
        if _is_valid_css_selector_part(cleaned):
            valid.append(cleaned)
    return ", ".join(dict.fromkeys(valid))


# Standard Dalvik bytecode instruction width table (in 16-bit code units)
_DALVIK_OP_WIDTH = [1] * 256
for _op in (
    [0x02, 0x05, 0x08, 0x13, 0x15, 0x16, 0x19, 0x1A, 0x1C, 0x1F, 0x20, 0x22, 0x23, 0x29]
    + list(range(0x2D, 0x3E))
    + list(range(0x44, 0x6E))
    + list(range(0x90, 0xB0))
    + list(range(0xD0, 0xE3))
):
    _DALVIK_OP_WIDTH[_op] = 2
for _op in (
    [0x03, 0x06, 0x09, 0x14, 0x17, 0x1B, 0x24, 0x25, 0x26, 0x2A, 0x2B, 0x2C]
    + [0x6E, 0x6F, 0x70, 0x71, 0x72, 0x74, 0x75, 0x76, 0x77, 0x78]
    + [0xFA, 0xFC, 0xFD]
):
    _DALVIK_OP_WIDTH[_op] = 3
_DALVIK_OP_WIDTH[0x18] = 5
_DALVIK_OP_WIDTH[0xFB] = 4

_JSOUP_TARGET_CLASSES = frozenset({
    "Lorg/jsoup/nodes/Element;",
    "Lorg/jsoup/nodes/Document;",
    "Lorg/jsoup/select/Elements;",
})
_NEXT_PAGE_HINT_RE = re.compile(
    r"(?:^|[.#\s>:\[])(?:next|pager|pagination|page-numbers|wp-pagenavi|load-?more|chevron-right|arrow-right|fa-angle-right|raquo|›|»)",
    re.IGNORECASE,
)
_NOISE_SELECTOR_PREFIXES = ("link[", "meta[", "head", "script", "style", "html", "body", "title")


def _decode_dalvik_events(
    insns: bytes,
    strings: List[str],
    methods: List[tuple[str, str, str]],
    fields: List[tuple[str, str, str]],
) -> List[tuple[str, Any]]:
    """Decode key Dalvik bytecode events (const-string, field get/put, invoke-*) cleanly."""
    events: List[tuple[str, Any]] = []
    ip = 0
    n = len(insns)
    n_str = len(strings)
    n_m = len(methods)
    n_f = len(fields)
    while ip + 1 < n:
        op = insns[ip]
        if op == 0x00 and insns[ip + 1] != 0x00:
            ident = insns[ip + 1]
            if ident == 0x01 and ip + 3 < n:
                sz, = struct.unpack_from("<H", insns, ip + 2)
                ip += (sz * 2 + 4) * 2
                continue
            if ident == 0x02 and ip + 3 < n:
                sz, = struct.unpack_from("<H", insns, ip + 2)
                ip += (sz * 4 + 2) * 2
                continue
            if ident == 0x03 and ip + 7 < n:
                ew, sz = struct.unpack_from("<HI", insns, ip + 2)
                ip += ((sz * ew + 1) // 2 + 4) * 2
                continue
        if op == 0x1A and ip + 3 < n:
            idx, = struct.unpack_from("<H", insns, ip + 2)
            if idx < n_str:
                events.append(("str", strings[idx]))
        elif op == 0x1B and ip + 5 < n:
            idx, = struct.unpack_from("<I", insns, ip + 2)
            if idx < n_str:
                events.append(("str", strings[idx]))
        elif op in (0x54, 0x62) and ip + 3 < n:  # iget-object / sget-object
            fidx, = struct.unpack_from("<H", insns, ip + 2)
            if fidx < n_f:
                events.append(("getfield", fields[fidx]))
        elif op in (0x5B, 0x69) and ip + 3 < n:  # iput-object / sput-object
            fidx, = struct.unpack_from("<H", insns, ip + 2)
            if fidx < n_f:
                events.append(("putfield", fields[fidx]))
        elif op in (0x6E, 0x6F, 0x70, 0x71, 0x72, 0x74, 0x75, 0x76, 0x77, 0x78) and ip + 5 < n:
            midx, = struct.unpack_from("<H", insns, ip + 2)
            if midx < n_m:
                events.append(("call", methods[midx]))
        ip += _DALVIK_OP_WIDTH[op] * 2
    return events


def _reconstruct_httpurl_builder_path(events: List[tuple[str, Any]], *, for_search: bool = False) -> tuple[str, str]:
    """Reconstruct relative path & query parameter from OkHttp HttpUrl.Builder calls."""
    segments: List[str] = []
    query_params: List[tuple[str, str]] = []
    search_param = ""
    recent_strs: List[str] = []
    for kind, val in events:
        if kind == "str" and isinstance(val, str):
            recent_strs.append(val)
            if len(recent_strs) > 4:
                recent_strs.pop(0)
        elif kind == "call":
            cc, mm, _ = val
            if "HttpUrl$Builder" not in cc:
                continue
            if mm in ("addPathSegment", "addEncodedPathSegment", "addPathSegments", "addEncodedPathSegments") and recent_strs:
                seg = recent_strs[-1].strip("/")
                if seg and not any(ch.isspace() for ch in seg) and len(seg) <= 40:
                    segments.append(seg)
                recent_strs.clear()
            elif mm in ("addQueryParameter", "addEncodedQueryParameter") and recent_strs:
                if len(recent_strs) >= 2 and not any(ch.isspace() for ch in recent_strs[-2]) and len(recent_strs[-2]) <= 30:
                    k, v = recent_strs[-2].strip(), recent_strs[-1].strip()
                else:
                    k, v = recent_strs[-1].strip(), ""
                if k and re.fullmatch(r"[A-Za-z0-9_.\[\]-]+", k):
                    if for_search and k.lower() in ("s", "q", "query", "keyword", "search", "title", "story", "k", "term", "name"):
                        search_param = k
                        query_params.append((k, "{query}"))
                    elif k.lower() in ("page", "p", "paged"):
                        query_params.append((k, "1"))
                    elif v and len(v) <= 30 and not any(ch.isspace() for ch in v):
                        query_params.append((k, v))
                recent_strs.clear()
    if not segments and not query_params:
        return "", search_param
    path = "/" + "/".join(segments) if segments else "/"
    if query_params:
        qs = "&".join(f"{k}={v}" for k, v in dict.fromkeys(query_params))
        path = f"{path}?{qs}"
    return path, search_param


def _reconstruct_search_path(m_strs: List[str], existing_param: str = "") -> tuple[str, str]:
    """Reconstruit le chemin de recherche et le paramètre requête depuis searchAnimeRequest."""
    query_param = existing_param
    candidates: List[str] = []
    has_page_prefix = False
    for raw in m_strs:
        if not isinstance(raw, str):
            continue
        s = raw.strip()
        if s in ("s", "keyword", "story", "q", "query", "search", "title", "k", "term"):
            query_param = s
            continue
        if s.endswith("/page/") and not any(ch.isspace() for ch in s):
            has_page_prefix = True
        if (s.startswith("/") or ("?" in s and not s.startswith("&") and "://" not in s)) and _is_usable_path_fragment(s):
            candidates.append(s)

    if not candidates:
        return "", query_param

    # Préférer les chemins qui contiennent un paramètre GET ou un segment /search/, plutôt qu'un préfixe nu /page/
    scored = sorted(
        candidates,
        key=lambda p: (
            "?" in p and "=" in p,
            "?" in p,
            "search" in p.lower() or "filter" in p.lower(),
            not p.endswith("/page/"),
            len(p),
        ),
        reverse=True,
    )
    chosen = scored[0]
    if chosen.startswith("/?") and has_page_prefix and "/page/" not in chosen:
        chosen = f"/page/1/{chosen.lstrip('/')}"
    elif chosen.endswith("/page/"):
        chosen = chosen + "1/"
    if chosen.endswith("="):
        chosen = chosen + "{query}"
    elif (
        "?" not in chosen
        and "{query}" not in chosen
        and not query_param
        and (chosen.endswith("/search/") or chosen.endswith("/search/title/") or ("/search/" in chosen and chosen.endswith("/")))
    ):
        chosen = chosen + "{query}"

    if not query_param:
        m_param = re.search(r"[?&]([a-zA-Z0-9_-]+)=\{query\}", chosen)
        if m_param:
            query_param = m_param.group(1)

    return chosen, query_param


class AniyomiDexParser:
    """Analyseur pur-Python pour décompiler et convertir les règles de scraping d'un APK Aniyomi."""

    @staticmethod
    def parse_apk(apk_bytes: bytes, pkg_name: str = "", default_base_url: str = "", *, strict: bool = False) -> SourceRecipe:
        """Extrait classes.dex depuis un APK et analyse les méthodes de scraping."""
        clean_default = default_base_url.rstrip("/") if _is_valid_base_url(default_base_url) else ""
        recipe = SourceRecipe(pkg=pkg_name, base_url=clean_default)
        try:
            with zipfile.ZipFile(io.BytesIO(apk_bytes)) as z:
                dex_names = [n for n in z.namelist() if n.endswith(".dex")]
                all_dex_data = [z.read(n) for n in dex_names]
        except Exception as e:
            logger.error("[dex_parser] Erreur ouverture ZIP de l'APK: %s", e)
            if strict:
                raise ValueError('Impossible de lire les fichiers DEX de l’APK.') from e
            AniyomiDexParser._fill_heuristics(recipe)
            return recipe

        for dex in all_dex_data:
            try:
                AniyomiDexParser._parse_dex_data(dex, recipe)
            except Exception as e:
                logger.warning("[dex_parser] Erreur analyse DEX: %s", e)
                if strict:
                    raise ValueError('Impossible d’analyser les fichiers DEX de l’APK.') from e

        # Complétion heuristique et profils Aniyomi/Anikku
        AniyomiDexParser._fill_heuristics(recipe)
        return recipe

    @staticmethod
    def _read_uleb128(data: bytes, pos: int):
        val = 0
        shift = 0
        while True:
            b = data[pos]
            pos += 1
            val |= (b & 0x7F) << shift
            if (b & 0x80) == 0:
                break
            shift += 7
        return val, pos

    @staticmethod
    def _parse_dex_data(dex: bytes, recipe: SourceRecipe):
        if len(dex) < 0x70 or dex[:4] != b"dex\n":
            return

        # 1. String IDs
        string_ids_size, string_ids_off = struct.unpack_from("<II", dex, 0x38)
        strings: List[str] = []
        for i in range(string_ids_size):
            off, = struct.unpack_from("<I", dex, string_ids_off + i * 4)
            pos = off
            while dex[pos] & 0x80:
                pos += 1
            pos += 1
            end = dex.find(b"\x00", pos)
            strings.append(dex[pos:end].decode("utf-8", errors="replace"))

        recipe.raw_strings = [
            s for s in strings
            if 1 < len(s) < 120 and any(c in s for c in [".", "/", "http", "div", "span", "a", "img", "search", "genre", "page"])
        ]

        # 2. Type IDs
        type_ids_size, type_ids_off = struct.unpack_from("<II", dex, 0x40)
        types = [strings[struct.unpack_from("<I", dex, type_ids_off + i * 4)[0]] for i in range(type_ids_size)]

        # 2b. Proto IDs (return types)
        proto_ids_size, proto_ids_off = struct.unpack_from("<II", dex, 0x48)
        proto_returns: List[str] = []
        for i in range(proto_ids_size):
            _, ret_type_idx, _ = struct.unpack_from("<III", dex, proto_ids_off + i * 12)
            proto_returns.append(types[ret_type_idx] if ret_type_idx < len(types) else "")

        # 2c. Field IDs
        field_ids_size, field_ids_off = struct.unpack_from("<II", dex, 0x50)
        fields: List[tuple[str, str, str]] = []
        for i in range(field_ids_size):
            fc_idx, ft_idx, fn_idx = struct.unpack_from("<HHI", dex, field_ids_off + i * 8)
            fields.append((
                types[fc_idx] if fc_idx < len(types) else "",
                types[ft_idx] if ft_idx < len(types) else "",
                strings[fn_idx] if fn_idx < len(strings) else "",
            ))

        # 3. Method IDs
        method_ids_size, method_ids_off = struct.unpack_from("<II", dex, 0x58)
        methods: List[tuple[str, str, str]] = []
        for i in range(method_ids_size):
            c_idx, p_idx, n_idx = struct.unpack_from("<HHI", dex, method_ids_off + i * 8)
            methods.append((
                types[c_idx] if c_idx < len(types) else "",
                strings[n_idx] if n_idx < len(strings) else "",
                proto_returns[p_idx] if p_idx < len(proto_returns) else "",
            ))

        # 4. Class Defs & Méthodes (avec hiérarchie d'héritage + événements Dalvik complets)
        class_defs_size, class_defs_off = struct.unpack_from("<II", dex, 0x60)
        class_Hierarchy: Dict[str, str] = {}
        class_methods: Dict[str, Dict[str, List[str]]] = {}
        class_method_events: Dict[tuple[str, str], List[tuple[str, List[tuple[str, Any]]]]] = {}
        string_getters: Dict[tuple[str, str], str] = {}
        string_fields: Dict[tuple[str, str], str] = {}

        for c in range(class_defs_size):
            class_idx, access_flags, superclass_idx, interfaces_off, source_file_idx, annotations_off, class_data_off, static_values_off = struct.unpack_from(
                "<IIIIIIII", dex, class_defs_off + c * 32
            )
            c_type = types[class_idx] if class_idx < len(types) else ""
            s_type = types[superclass_idx] if superclass_idx != 0xFFFFFFFF and superclass_idx < len(types) else ""
            if c_type:
                class_Hierarchy[c_type] = s_type
                class_methods.setdefault(c_type, {})

            if class_data_off == 0 or not c_type:
                continue

            pos = class_data_off
            num_static_fields, pos = AniyomiDexParser._read_uleb128(dex, pos)
            num_instance_fields, pos = AniyomiDexParser._read_uleb128(dex, pos)
            num_direct_methods, pos = AniyomiDexParser._read_uleb128(dex, pos)
            num_virtual_methods, pos = AniyomiDexParser._read_uleb128(dex, pos)

            for _ in range(num_static_fields + num_instance_fields):
                _, pos = AniyomiDexParser._read_uleb128(dex, pos)
                _, pos = AniyomiDexParser._read_uleb128(dex, pos)

            for m_count in (num_direct_methods, num_virtual_methods):
                method_idx = 0
                for _ in range(m_count):
                    diff, pos = AniyomiDexParser._read_uleb128(dex, pos)
                    method_idx += diff
                    m_flags, pos = AniyomiDexParser._read_uleb128(dex, pos)
                    code_off, pos = AniyomiDexParser._read_uleb128(dex, pos)
                    if code_off > 0 and method_idx < len(methods):
                        m_class, m_name, m_ret = methods[method_idx]
                        registers_size, ins_size, outs_size, tries_size, debug_info_off, insns_size = struct.unpack_from("<HHHHII", dex, code_off)
                        insns_off = code_off + 16
                        insns = dex[insns_off:insns_off + insns_size * 2]

                        events = _decode_dalvik_events(insns, strings, methods, fields)
                        class_method_events.setdefault((c_type, m_name), []).append((m_ret, events))

                        m_strings = [v for k, v in events if k == "str"]
                        if m_strings:
                            existing = class_methods[c_type].get(m_name, [])
                            class_methods[c_type][m_name] = existing + m_strings

                        if m_ret == "Ljava/lang/String;" and len(m_strings) == 1 and insns_size <= 16:
                            string_getters[(c_type, m_name)] = m_strings[0]

                        if m_name in ("<init>", "<clinit>"):
                            last_s: Optional[str] = None
                            for k, v in events:
                                if k == "str":
                                    last_s = v
                                elif k == "putfield" and last_s is not None:
                                    fc, ft, fn = v
                                    if ft == "Ljava/lang/String;":
                                        string_fields[(fc, fn)] = last_s
                                    last_s = None
                                elif k == "call":
                                    last_s = None

        # Détection du thème Multisrc éventuel
        for c_type, s_type in class_Hierarchy.items():
            combined = f"{c_type} {s_type}".lower()
            if "datalifeengine" in combined:
                recipe.multisrc_theme = "datalifeengine"
            elif "dooplay" in combined:
                recipe.multisrc_theme = "dooplay"
            elif "wpanime" in combined:
                recipe.multisrc_theme = "wpanime"
            elif "madara" in combined:
                recipe.multisrc_theme = "madara"
            elif "zoro" in combined:
                recipe.multisrc_theme = "zoro"
            elif "animethemes" in combined or "themesia" in combined:
                recipe.multisrc_theme = "animethemes"

        # Identification des classes sources principales (AnimeHttpSource / ParsedAnimeHttpSource / Multisrc)
        source_base_markers = (
            "AnimeHttpSource",
            "ParsedAnimeHttpSource",
            "ConfigurableAnimeSource",
            "multisrc/dooplay",
            "multisrc/wpanime",
            "multisrc/madara",
            "multisrc/zoro",
            "multisrc/datalifeengine",
        )
        source_classes: List[str] = []
        extends_parsed_source = False
        for c_type in class_Hierarchy:
            cur = c_type
            visited = set()
            while cur and cur not in visited:
                visited.add(cur)
                parent = class_Hierarchy.get(cur, "")
                if "ParsedAnimeHttpSource" in parent or "multisrc/" in parent:
                    extends_parsed_source = True
                if any(marker in parent for marker in source_base_markers):
                    source_classes.append(c_type)
                    break
                cur = parent

        # Privilégier les classes feuilles concrètes (non sous-classées par une autre classe source)
        source_parents = {class_Hierarchy.get(sc, "") for sc in source_classes}
        concrete_sources = [sc for sc in source_classes if sc not in source_parents] or source_classes
        concrete_sources.sort(key=lambda c: ("animeextension" not in c, c))

        # Construire method_strings_map en priorisant la hiérarchie de la classe source principale
        method_strings_map: Dict[str, List[str]] = {}
        ordered_classes: List[str] = []
        for sc in concrete_sources + source_classes:
            cur = sc
            while cur and cur in class_methods and cur not in ordered_classes:
                ordered_classes.append(cur)
                cur = class_Hierarchy.get(cur, "")
        if not ordered_classes:
            ordered_classes = [c for c in class_methods if recipe.pkg.replace(".", "/") in c]

        # On parcourt en ordre inverse pour que les classes principales (en tête) gagnent
        for c_type in reversed(ordered_classes):
            for m_name, m_strs in class_methods.get(c_type, {}).items():
                method_strings_map[m_name] = m_strs

        # Extraction de base_url depuis la classe source principale (constructeur <init> ou getBaseUrl)
        if not _is_valid_base_url(recipe.base_url):
            recipe.base_url = ""
            for sc in ordered_classes:
                for m_name in ("getBaseUrl", "<init>", "<clinit>"):
                    for s in class_methods.get(sc, {}).get(m_name, []):
                        if _is_valid_base_url(s):
                            recipe.base_url = s.rstrip("/")
                            break
                    if recipe.base_url:
                        break
                if recipe.base_url:
                    break
        if not _is_valid_base_url(recipe.base_url):
            for s in strings:
                if _is_valid_base_url(s):
                    recipe.base_url = s.rstrip("/")
                    break

        # 4b. Traçage générique du graphe d'appels Dalvik (résilient à la minification R8 / extensions-lib 16)
        cm_classes = {c for c, _ in class_method_events}
        primary_chain: List[str] = []
        if concrete_sources:
            cur = concrete_sources[0]
            seen_ch: set[str] = set()
            while cur and cur not in seen_ch and cur in class_Hierarchy:
                seen_ch.add(cur)
                primary_chain.append(cur)
                cur = class_Hierarchy.get(cur, "")
        if not primary_chain:
            primary_chain = list(ordered_classes)

        def _resolve_owner(cls: str, mname: str) -> str:
            if cls in primary_chain:
                for ch in primary_chain:
                    if (ch, mname) in class_method_events:
                        return ch
            return cls

        def _trace_operation(entry_names: List[str], max_depth: int = 4) -> Dict[str, Any]:
            visited_keys: set[tuple[str, str]] = set()
            traced_strs: List[str] = []
            traced_events: List[tuple[str, Any]] = []
            select_calls: List[str] = []
            select_first_calls: List[str] = []
            uses_json_decoder = False
            uses_post_form = False

            def _dfs(cls: str, mn: str, depth: int) -> None:
                nonlocal uses_json_decoder, uses_post_form
                if depth > max_depth:
                    return
                owner = _resolve_owner(cls, mn)
                key = (owner, mn)
                if key in visited_keys or key not in class_method_events:
                    return
                visited_keys.add(key)
                for _, evs in class_method_events[key]:
                    last_str: Optional[str] = None
                    for k, v in evs:
                        traced_events.append((k, v))
                        if k == "str":
                            traced_strs.append(v)
                            last_str = v
                        elif k == "getfield":
                            fc, ft, fn = v
                            if ft == "Ljava/lang/String;":
                                fval = string_fields.get((fc, fn))
                                if fval is None and fc in primary_chain:
                                    for ch in primary_chain:
                                        if (ch, fn) in string_fields:
                                            fval = string_fields[(ch, fn)]
                                            break
                                if fval:
                                    traced_strs.append(fval)
                                    last_str = fval
                        elif k == "call":
                            cc, mm, _ = v
                            if mm in ("decodeFromString", "decodeFromBufferedSource", "parseAs") or cc == "Lorg/json/JSONObject;":
                                uses_json_decoder = True
                            if "FormBody" in cc or mm == "POST":
                                uses_post_form = True
                            ro = _resolve_owner(cc, mm)
                            if (ro, mm) in string_getters:
                                sv = string_getters[(ro, mm)]
                                traced_strs.append(sv)
                                last_str = sv
                            elif cc in _JSOUP_TARGET_CLASSES and mm in ("select", "selectFirst") and last_str:
                                cand = last_str.strip()
                                if (
                                    cand
                                    and not cand.lower().startswith(_NOISE_SELECTOR_PREFIXES)
                                    and _is_valid_css_selector_part(cand)
                                ):
                                    if mm == "select":
                                        select_calls.append(cand)
                                    else:
                                        select_first_calls.append(cand)
                            elif cc in cm_classes:
                                _dfs(cc, mm, depth + 1)
                                if mm == "<init>":
                                    for synth in ("invokeSuspend", "invoke", "call", "run"):
                                        if (cc, synth) in class_method_events:
                                            _dfs(cc, synth, depth + 1)

            if primary_chain:
                for en in entry_names:
                    _dfs(primary_chain[0], en, 0)
            return {
                "strs": traced_strs,
                "events": traced_events,
                "selects": list(dict.fromkeys(select_calls)),
                "select_firsts": list(dict.fromkeys(select_first_calls)),
                "uses_json": uses_json_decoder,
                "uses_post": uses_post_form,
            }

        traced_pop = _trace_operation(["getPopularAnime", "fetchPopularAnime", "popularAnimeParse", "popularAnimeRequest"])
        traced_lat = _trace_operation(["getLatestUpdates", "fetchLatestUpdates", "latestUpdatesParse", "latestUpdatesRequest"])
        traced_sea = _trace_operation(["getSearchAnime", "fetchSearchAnime", "searchAnimeParse", "searchAnimeRequest"])
        traced_det = _trace_operation(["getAnimeDetails", "fetchAnimeDetails", "animeDetailsParse", "animeDetailsRequest"])
        traced_ep = _trace_operation(["getAnimeEpisodeUpdate", "getEpisodeList", "fetchEpisodeList", "episodeListParse", "episodeListRequest"])

        # 5. Mapping des chaînes extraites vers la recette (noms non obfusqués en priorité)
        for m_name, m_strs in method_strings_map.items():
            if "popularAnimeSelector" in m_name and m_strs:
                recipe.popular_selector = m_strs[0]
            elif "popularAnimeNextPageSelector" in m_name and m_strs:
                recipe.popular_next_selector = m_strs[0]
            elif "latestUpdatesSelector" in m_name and m_strs:
                recipe.latest_selector = m_strs[0]
            elif "latestUpdatesNextPageSelector" in m_name and m_strs:
                recipe.latest_next_selector = m_strs[0]
            elif "searchAnimeSelector" in m_name and m_strs:
                recipe.search_selector = m_strs[0]
            elif "searchAnimeNextPageSelector" in m_name and m_strs:
                recipe.search_next_selector = m_strs[0]
            elif "episodeListSelector" in m_name and m_strs:
                recipe.episode_list_selector = m_strs[0]
            elif "popularAnimeRequest" in m_name:
                reconstructed = _reconstruct_request_path(m_strs)
                if reconstructed:
                    recipe.popular_request_path = reconstructed
            elif "latestUpdatesRequest" in m_name:
                reconstructed = _reconstruct_request_path(m_strs)
                if reconstructed:
                    recipe.latest_request_path = reconstructed
            elif "searchAnimeRequest" in m_name:
                search_path, detected_param = _reconstruct_search_path(m_strs)
                if search_path and (not recipe.search_request_path or len(search_path) >= len(recipe.search_request_path)):
                    recipe.search_request_path = search_path
                if detected_param:
                    recipe.search_query_param = detected_param
                if "POST" in m_strs or "FormBody" in m_strs or "do=search" in "".join(m_strs):
                    recipe.search_method = "POST"

        # 5b. Complétion via le graphe d'appels Dalvik (essentiel pour les APK R8 / extensions-lib 16)
        _TAG_OR_META_SEL_RE = re.compile(
            r"(?:^|[.#\s>])(?:tag|tags|genre|genres|meta-row|info-header|breadcrumb|social|share|comment)(?:$|[.#\s:\[])",
            re.IGNORECASE,
        )

        def _pick_card_selector(traced: Dict[str, Any]) -> str:
            for cand in traced["selects"]:
                if (
                    not _NEXT_PAGE_HINT_RE.search(cand)
                    and not _TAG_OR_META_SEL_RE.search(cand)
                    and cand.lower() not in ("a", "img", "span", "p", "div", "li")
                ):
                    return cand
            return ""

        def _pick_next_selector(traced: Dict[str, Any]) -> str:
            for cand in traced["select_firsts"] + traced["selects"]:
                if _NEXT_PAGE_HINT_RE.search(cand):
                    return cand
            return ""

        if not recipe.popular_selector:
            recipe.popular_selector = _pick_card_selector(traced_pop)
        if not recipe.popular_next_selector:
            recipe.popular_next_selector = _pick_next_selector(traced_pop)
        if not recipe.latest_selector:
            recipe.latest_selector = _pick_card_selector(traced_lat)
        if not recipe.latest_next_selector:
            recipe.latest_next_selector = _pick_next_selector(traced_lat)
        if not recipe.search_selector:
            recipe.search_selector = _pick_card_selector(traced_sea)
        if not recipe.search_next_selector:
            recipe.search_next_selector = _pick_next_selector(traced_sea)
        if not recipe.episode_list_selector:
            for cand in traced_ep["selects"]:
                if (
                    not _TAG_OR_META_SEL_RE.search(cand)
                    and cand.lower() not in ("a", "img", "span", "p", "div", "script", "meta")
                ):
                    recipe.episode_list_selector = cand
                    break

        if not recipe.popular_request_path:
            bp, _ = _reconstruct_httpurl_builder_path(traced_pop["events"], for_search=False)
            recipe.popular_request_path = _reconstruct_request_path(traced_pop["strs"]) or bp
        if not recipe.latest_request_path:
            bp, _ = _reconstruct_httpurl_builder_path(traced_lat["events"], for_search=False)
            recipe.latest_request_path = _reconstruct_request_path(traced_lat["strs"]) or bp
        if not recipe.search_request_path:
            sp, sparam = _reconstruct_search_path(traced_sea["strs"], recipe.search_query_param)
            if not sp:
                sp, sparam2 = _reconstruct_httpurl_builder_path(traced_sea["events"], for_search=True)
                sparam = sparam or sparam2
            if sp:
                recipe.search_request_path = sp
            if sparam:
                recipe.search_query_param = sparam
        if traced_sea["uses_post"] and recipe.search_method == "GET":
            if any(s in ("do=search", "subaction", "story") for s in traced_sea["strs"]):
                recipe.search_method = "POST"

        # Sélecteurs de détails & éléments enfants depuis les sous-graphes tracés
        for cand in traced_det["select_firsts"] + traced_det["selects"]:
            low_c = cand.lower()
            if not recipe.details_title_selector and re.search(r"(?:^|[.#\s>])(?:h[1-3]|page-title|entry-title|title)(?:$|[.#\s:\[])", low_c):
                recipe.details_title_selector = cand
            elif not recipe.details_synopsis_selector and any(tok in low_c for tok in ("synop", "desc", "story", "summary", "plot", "entry-content")):
                recipe.details_synopsis_selector = cand
            elif not recipe.details_genre_selector and any(tok in low_c for tok in ("genre", "tag", "categor", "metadata")):
                recipe.details_genre_selector = cand
            elif not recipe.details_thumb_selector and "img" in low_c:
                recipe.details_thumb_selector = cand

        for cand in traced_pop["select_firsts"] + traced_lat["select_firsts"] + traced_sea["select_firsts"]:
            low_c = cand.lower()
            if _NEXT_PAGE_HINT_RE.search(cand):
                continue
            if not recipe.item_thumb_selector and "img" in low_c:
                recipe.item_thumb_selector = cand
            elif not recipe.item_title_selector and re.search(r"(?:title|\bh[1-4]\b|\.name\b|\.tt\b|anime-title|film-name|serie-title|entry-title)", low_c):
                recipe.item_title_selector = cand
            elif not recipe.item_link_selector and (low_c == "a" or low_c.startswith("a.") or " a" in low_c or "[href" in low_c):
                recipe.item_link_selector = cand

        if any(
            isinstance(s, str) and s.strip().lower() == "not used"
            for s in method_strings_map.get("latestUpdatesRequest", []) + method_strings_map.get("latestUpdatesSelector", []) + traced_lat["strs"]
        ):
            recipe.supports_latest = False

        details_strs = [s.strip() for s in method_strings_map.get("animeDetailsParse", []) if isinstance(s, str)]
        for cand in details_strs:
            if not _is_valid_css_selector_part(cand):
                continue
            low_cand = cand.lower()
            if not recipe.details_title_selector and re.search(r"(?:^|[.#\s>])(?:h[1-3]|page-title|entry-title|title)(?:$|[.#\s:\[])", low_cand):
                recipe.details_title_selector = cand
            elif not recipe.details_genre_selector and any(tok in low_cand for tok in ("genre", "tag", "categor", "metadata")):
                recipe.details_genre_selector = cand

        if not recipe.episode_list_selector and (
            any(isinstance(s, str) and s.strip().lower() == "not used" for s in method_strings_map.get("episodeListSelector", []))
            or (
                "episodeListParse" in method_strings_map
                and any(marker in " ".join(strings) for marker in ("html5player.setVideoUrl", "setVideoHLS", "VideoUrlHigh"))
            )
        ):
            recipe.runtime["single_video"] = True

        # Extraction des sélecteurs depuis *AnimeParse si *AnimeSelector n'est pas utilisé
        def _is_non_card_selector(sc: str) -> bool:
            low = sc.lower()
            if sc.startswith(("link[", "meta[", "head", "script", "style")):
                return True
            if re.search(
                r"(?:^|[.#\s>])(?:next|prev|previous|pagination|pager|page-numbers|wp-pagenavi|breadcrumb|nav-links)(?:$|[\s.#:\[])",
                low,
            ):
                return True
            if re.fullmatch(r"(?:a|li|span|div)[.#](?:next|prev|footer|header|menu|nav)", low):
                return True
            return False

        def _extract_css_from_parse(m_strs: List[str]) -> str:
            cands = []
            for s in m_strs:
                sc = s.strip()
                if not sc or _is_non_card_selector(sc):
                    continue
                if any(sc.startswith(p) for p in ("div.", "ul.", "li.", "article", "#", ".")):
                    if " " in sc or "." in sc or "#" in sc or ">" in sc:
                        cands.append(sc)
            return ", ".join(dict.fromkeys(cands[:3]))

        if not recipe.popular_selector and "popularAnimeParse" in method_strings_map:
            sel = _extract_css_from_parse(method_strings_map["popularAnimeParse"])
            if sel:
                recipe.popular_selector = sel
        if not recipe.latest_selector and "latestUpdatesParse" in method_strings_map:
            sel = _extract_css_from_parse(method_strings_map["latestUpdatesParse"])
            if sel:
                recipe.latest_selector = sel
        if not recipe.search_selector and "searchAnimeParse" in method_strings_map:
            sel = _extract_css_from_parse(method_strings_map["searchAnimeParse"])
            if sel:
                recipe.search_selector = sel

        # Element functions expose selectors independently of page-level selectors.
        for method in ("popularAnimeFromElement", "latestUpdatesFromElement", "searchAnimeFromElement"):
            values = method_strings_map.get(method, [])
            for value in values:
                low = value.lower()
                if (
                    not value.startswith(("http", "//", "(", "[", "/"))
                    and "href" not in low
                    and len(value) <= 60
                    and re.search(r"(?:title|\bh[1-4]\b|\.name\b|\.tt\b|anime-title|film-name|serie-title|entry-title)", low)
                ):
                    recipe.item_title_selector = recipe.item_title_selector or value
                elif "img" in low and not value.startswith(("http", "//")):
                    recipe.item_thumb_selector = recipe.item_thumb_selector or value

        dex_has_selectors = any(
            bool(getattr(recipe, f))
            for f in ("popular_selector", "latest_selector", "search_selector", "episode_list_selector")
        )
        uses_jsoup = any("Lorg/jsoup/" in t or "JsoupExtensionsKt" in t for t in types)
        listing_uses_json = traced_pop["uses_json"] or traced_lat["uses_json"] or traced_sea["uses_json"]
        if source_classes and not extends_parsed_source and not dex_has_selectors:
            method_tokens = " ".join(
                s.lower()
                for s in (
                    [x for m_strs in method_strings_map.values() for x in m_strs if isinstance(x, str)]
                    + traced_pop["strs"]
                    + traced_lat["strs"]
                    + traced_sea["strs"]
                )
                if isinstance(s, str)
            )
            has_explicit_api_marker = any(
                tok in method_tokens
                for tok in ("graphql", "application/json", "/api/", "query {", "mutation ", "bearer ")
            )
            # Never treat an HTML/Jsoup extensions-lib 16 APK as API-only solely because
            # SAnime.memo references kotlinx.serialization. Only mark API-only when Jsoup
            # is absent OR listings clearly decode JSON/GraphQL with zero HTML selectors.
            if (not uses_jsoup) or (listing_uses_json and has_explicit_api_marker):
                recipe.runtime["_dex_direct_api"] = True
                api_plan = AniyomiDexParser._extract_api_plan(
                    recipe=recipe,
                    strings=strings,
                    types=types,
                    class_method_events=class_method_events,
                    traced_pop=traced_pop,
                    traced_lat=traced_lat,
                    traced_sea=traced_sea,
                    traced_det=traced_det,
                    traced_ep=traced_ep,
                )
                if api_plan:
                    recipe.runtime["api_plan"] = api_plan

        # Literal label/path pairs in source constructors (e.g. DLE genres).
        # Restrict extraction to the source hierarchy, never bundled extractors.
        for values in method_strings_map.values():
            for label, path in zip(values, values[1:]):
                if path.startswith('/genre/') and path.endswith('/') and 1 < len(label) < 50 and not label.startswith(('/', 'http')):
                    recipe.filter_tags.setdefault(label, path.strip('/').split('/')[-1])

        # Extraction des filtres AnimeFilter depuis les classes du DEX (uniquement les sous-classes d'AnimeFilter)
        for c_type, s_type in class_Hierarchy.items():
            if "AnimeFilter" in s_type:
                init_strs = class_methods.get(c_type, {}).get("<init>", []) + class_methods.get(c_type, {}).get("<clinit>", [])
                clean_tokens = [
                    t for t in init_strs
                    if 1 <= len(t) <= 40 and not t.startswith(("http", "L", "[L", "(", "kotlin", "java", "_"))
                ]
                # Ignorer le titre initial du filtre si le nombre d'éléments est impair
                if len(clean_tokens) >= 7 and len(clean_tokens) % 2 == 1:
                    clean_tokens = clean_tokens[1:]
                if len(clean_tokens) >= 6 and len(clean_tokens) % 2 == 0:
                    pairs = list(zip(clean_tokens[0::2], clean_tokens[1::2]))
                    if any(v in ("latest", "views", "rating", "trending", "alphabet", "new-manga", "created_at_unix", "likes") for _, v in pairs):
                        for label, val in pairs:
                            if val and label:
                                recipe.filter_orders.setdefault(label, val)
                    elif len(pairs) >= 5 and all(" " not in v or "+" in v or v == "" for _, v in pairs[:5]):
                        for label, val in pairs:
                            if val and not val.startswith("/") and label.lower() not in ("tous", "all", "<select>", "select", "tout", "-----"):
                                recipe.filter_tags.setdefault(label, val)

        # Expressions régulières vidéo
        for s in strings:
            if "<iframe" in s:
                recipe.video_iframe_regex = s
                break

    @staticmethod
    def _extract_api_plan(
        *,
        recipe: "SourceRecipe",
        strings: List[str],
        types: List[str],
        class_method_events: Dict[tuple[str, str], List[tuple[str, List[tuple[str, Any]]]]],
        traced_pop: Dict[str, Any],
        traced_lat: Dict[str, Any],
        traced_sea: Dict[str, Any],
        traced_det: Dict[str, Any],
        traced_ep: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        """Extract a generic REST JSON / GraphQL execution plan from an API-based DEX."""
        from animelab.services.extensions.aniyomi.api_interpreter import (
            extract_serial_descriptor_schemas,
            normalize_graphql_query,
        )

        schema_fields = extract_serial_descriptor_schemas(class_method_events)
        requires_crypto = any(
            t in types for t in ("Ljavax/crypto/Cipher;", "Ljavax/crypto/Mac;", "Ljavax/crypto/spec/SecretKeySpec;")
        )
        requires_js = any(
            any(tok in t.lower() for tok in ("quickjs", "webview", "rhino", "duktape"))
            for t in types
        )

        # 1. Detect GraphQL endpoint and queries
        graphql_endpoint = ""
        graphql_rel_path = next(
            (s.strip() for s in strings if s.strip().startswith("/") and "graphql" in s.lower() and " " not in s.strip() and len(s.strip()) < 80),
            "",
        )
        for s in strings:
            sc = s.strip()
            if not sc or len(sc) > 200:
                continue
            low = sc.lower()
            if low.startswith(("https://", "http://")) and "graphql" in low and _is_valid_base_url(sc.split("?", 1)[0]):
                graphql_endpoint = sc
                if graphql_rel_path and not sc.rstrip("/").lower().endswith(graphql_rel_path.lower()):
                    parsed_gql = sc.split("://", 1)[1]
                    if "/" not in parsed_gql:
                        graphql_endpoint = sc.rstrip("/") + graphql_rel_path
                break
        if not graphql_endpoint:
            for s in strings:
                sc = s.strip()
                if sc.lower().startswith("graphql.") and "." in sc and " " not in sc and len(sc) < 100:
                    graphql_endpoint = f"https://{sc}{graphql_rel_path if graphql_rel_path else ''}"
                    break
        if not graphql_endpoint and recipe.base_url and graphql_rel_path:
            graphql_endpoint = recipe.base_url.rstrip("/") + graphql_rel_path

        graphql_queries: Dict[str, str] = {}
        op_traces = {
            "popular": traced_pop["strs"],
            "latest": traced_lat["strs"],
            "search": traced_sea["strs"],
            "detail": traced_det["strs"] + traced_ep["strs"],
        }
        for op_name, op_strs in op_traces.items():
            for raw in op_strs:
                if isinstance(raw, str) and "{" in raw and "}" in raw and ("query" in raw.lower() or "mutation" in raw.lower()):
                    norm = normalize_graphql_query(raw)
                    if norm and len(norm) >= 20:
                        graphql_queries[op_name] = norm
                        break
        # Fallback: scan full string pool for GraphQL queries when R8 hid them in companion objects
        if graphql_endpoint and len(graphql_queries) < 2:
            for raw in strings:
                if "{" in raw and "}" in raw and ("query " in raw.lower() or "query(" in raw.lower()):
                    norm = normalize_graphql_query(raw)
                    if not norm or len(norm) < 25:
                        continue
                    low_q = norm.lower()
                    if "detail" not in graphql_queries and ("$id" in low_q or "media(" in low_q or "episodes" in low_q):
                        graphql_queries["detail"] = norm
                    elif "popular" not in graphql_queries and ("$page" in low_q or "$sort" in low_q or "page(" in low_q):
                        graphql_queries["popular"] = norm
                    elif "search" not in graphql_queries and ("$search" in low_q or "$query" in low_q):
                        graphql_queries["search"] = norm

        # 2. Detect REST API base URL and operation endpoints
        api_base_url = recipe.base_url.rstrip("/")
        for s in traced_pop["strs"] + traced_lat["strs"] + traced_sea["strs"] + strings:
            sc = s.strip().rstrip("/")
            if not sc or len(sc) > 160:
                continue
            low = sc.lower()
            if low.startswith(("https://api.", "https://")) and ("/api" in low or "api." in low):
                if _is_valid_base_url(sc) and "themoviedb.org" not in low and "github" not in low:
                    api_base_url = sc
                    break

        def _pick_api_path(traced: Dict[str, Any], fallback_path: str = "", *, keywords: tuple[str, ...] = ()) -> str:
            if fallback_path and fallback_path != "/":
                return fallback_path
            for raw in traced["strs"]:
                sc = raw.strip()
                if not sc or len(sc) > 180 or " " in sc:
                    continue
                if sc.startswith(("https://", "http://")) and ("/api" in sc.lower() or sc.lower().endswith(".json") or ".php" in sc.lower()):
                    if _is_valid_base_url(sc.split("?", 1)[0]):
                        return sc
                if sc.startswith("/") and ("/api" in sc.lower() or sc.lower().endswith(".json") or "?" in sc):
                    if _is_usable_path_fragment(sc):
                        return sc
            if keywords:
                for raw in strings:
                    sc = raw.strip()
                    if not sc or len(sc) > 160 or " " in sc:
                        continue
                    low = sc.lower()
                    if (sc.startswith("/api/") or sc.startswith("/v1/") or sc.startswith("/v2/") or (sc.startswith("https://") and "/api/" in low)) and any(k in low for k in keywords):
                        return sc
            return ""

        popular_path = _pick_api_path(
            traced_pop,
            recipe.popular_request_path,
            keywords=("popular", "top", "trending", "getall", "archive", "catalog", "anime", "list", "discover"),
        )
        latest_path = _pick_api_path(
            traced_lat,
            recipe.latest_request_path,
            keywords=("latest", "recent", "new", "update", "home", "release"),
        )
        search_path = _pick_api_path(
            traced_sea,
            recipe.search_request_path,
            keywords=("search", "fsearch", "find", "query"),
        )
        detail_path = _pick_api_path(
            traced_det,
            "",
            keywords=("detail", "info", "show", "anime/", "series/", "get.php"),
        )
        episodes_path = _pick_api_path(
            traced_ep,
            "",
            keywords=("episode", "episodes", "chapters", "videos"),
        )

        has_gql = bool(graphql_endpoint and graphql_queries)
        has_rest = bool(popular_path or latest_path or search_path)
        if not has_gql and not has_rest:
            return None

        return {
            "kind": "graphql" if has_gql else "rest_json",
            "api_base_url": api_base_url,
            "graphql_endpoint": graphql_endpoint,
            "graphql_queries": graphql_queries,
            "popular_path": popular_path,
            "latest_path": latest_path or popular_path,
            "search_path": search_path,
            "detail_path": detail_path,
            "episodes_path": episodes_path,
            "popular_method": "POST" if traced_pop.get("uses_post") and not popular_path.startswith("/") else "GET",
            "latest_method": "POST" if traced_lat.get("uses_post") and not latest_path.startswith("/") else "GET",
            "search_method": "POST" if (recipe.search_method == "POST" or traced_sea.get("uses_post")) and not ("?" in search_path or "{query}" in search_path) else "GET",
            "schema_fields": schema_fields,
            "requires_crypto": requires_crypto,
            "requires_js": requires_js,
        }

    @staticmethod
    def _fill_heuristics(recipe: SourceRecipe):
        """Remplit les sélecteurs génériques manquants sans aucun profil de site codé en dur."""
        compile_operations(recipe)

        dex_direct_api = bool(recipe.runtime.pop("_dex_direct_api", False))
        has_runtime_handler = any(
            k in recipe.runtime for k in ("catalogue", "search", "listing_expansion", "episodes", "players", "api_plan")
        )
        has_selectors = any(
            bool(getattr(recipe, f))
            for f in ("popular_selector", "latest_selector", "search_selector", "episode_list_selector")
        )
        if dex_direct_api and not recipe.multisrc_theme and not has_runtime_handler and not has_selectors:
            recipe.runtime["api_only_apk"] = True
            return
        if dex_direct_api and recipe.runtime.get("api_plan") and not has_selectors:
            # Keep api_only_apk False when an executable pure-Python API plan exists;
            # container.py will execute api_plan (and Desktop JVM takes precedence when available).
            recipe.runtime.pop("api_only_apk", None)
            return

        _sync_search_and_latest_selectors(recipe)

        # Détection générique depuis raw_strings si encore incomplet
        if not recipe.search_selector or not recipe.popular_selector:
            container_candidates = []
            for s in recipe.raw_strings:
                s_clean = s.strip()
                if not s_clean or len(s_clean) < 3 or len(s_clean) > 80:
                    continue
                if s_clean.startswith(('http', '//', '(', 'L', '[L', '#EXT', '"', '%.', 'data:', 'android.')):
                    continue
                if re.search(r'[\(\)\{\}\*\+\?\$\\\^]', s_clean):
                    continue
                if any(k in s_clean for k in ['#list_catalog', 'containerAjouts', 'catalog-card', 'ml-item', 'film_list', 'archive-content', 'c-tabs-item', 'result-item', 'movie-poster']):
                    container_candidates.append(s_clean)
                elif s_clean.startswith(('#', '.', 'div', 'article')) and any(c in s_clean for c in ['#', '.', '>', ' ']):
                    if any(w in s_clean for w in ['poster', 'card', 'item', 'content', 'article', 'thumb', 'entry']):
                        container_candidates.append(s_clean)

            if container_candidates:
                chosen_selector = ", ".join(dict.fromkeys(container_candidates))
                if not recipe.search_selector:
                    recipe.search_selector = chosen_selector
                if not recipe.popular_selector:
                    recipe.popular_selector = chosen_selector

        _sync_search_and_latest_selectors(recipe)

        # Assainir tous les sélecteurs extraits (éliminer fragments cassés, chaînes littérales non CSS et pollution fiche -> catalogue)
        for cat_field in ("popular_selector", "latest_selector", "search_selector"):
            setattr(recipe, cat_field, _sanitize_selector(getattr(recipe, cat_field), exclude_detail_only=True))
        for other_field in (
            "popular_next_selector", "latest_next_selector", "search_next_selector",
            "episode_list_selector", "item_link_selector", "item_title_selector", "item_thumb_selector",
        ):
            setattr(recipe, other_field, _sanitize_selector(getattr(recipe, other_field), exclude_detail_only=False))

        # Reconnaissance du thème AnimeThemes / Themesia (listupd + eplister)
        if not recipe.multisrc_theme and (
            "div.listupd" in recipe.popular_selector
            or "div.eplister" in recipe.episode_list_selector
            or any("div.listupd" in s for s in recipe.raw_strings)
        ) and any("div.eplister" in s for s in recipe.raw_strings):
            recipe.multisrc_theme = "animethemes"
            recipe.popular_selector = "div.listupd article, .listupd article"
            recipe.latest_selector = recipe.latest_selector or recipe.popular_selector
            recipe.search_selector = recipe.search_selector or recipe.popular_selector
            recipe.episode_list_selector = recipe.episode_list_selector or "div.eplister ul li a, .eplister > ul > li > a"
            recipe.item_link_selector = "a.tip[href], a[href]"
            recipe.item_title_selector = ".tt, h2, a[title]"
            recipe.item_thumb_selector = "img[src], img[data-src]"

        # Format de recherche
        if not recipe.search_request_path:
            if "search" in recipe.raw_strings and "/catalogue/" in recipe.raw_strings:
                recipe.search_request_path = "/catalogue/?search={query}"
                recipe.search_query_param = "search"
            elif recipe.search_query_param:
                recipe.search_request_path = f"/?{recipe.search_query_param}={{query}}"
            else:
                recipe.search_request_path = "/?s={query}"

        # Éléments enfants par défaut
        if not recipe.item_title_selector:
            recipe.item_title_selector = "h3, h2, .title, .post-title, a.title, .entry-title, .card-title, img[alt]"
        if not recipe.item_link_selector:
            recipe.item_link_selector = "a[href]"
        if not recipe.item_thumb_selector:
            recipe.item_thumb_selector = "img[src], img[data-src], img[loading], .poster img"
        if not recipe.episode_link_selector:
            recipe.episode_link_selector = "a[href], option"
        if not recipe.episode_name_selector:
            recipe.episode_name_selector = "a, span, option"
