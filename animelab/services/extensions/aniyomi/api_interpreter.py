"""Generic pure-Python REST JSON & GraphQL interpreter for Aniyomi/Anikku API recipes.

Provides zero-JVM fallback execution on Desktop when an APK communicates over
JSON or GraphQL APIs without requiring compiled native crypto or JS execution.
All HTTP calls go through AnimeLab's SSRF-checked, cookie-aware `source_http`.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import quote, quote_plus, urljoin, urlparse

from animelab.models.anime import AnimeDetail, AnimeResult, Episode
from animelab.services.extensions.observability import APIOnlyExtensionError
from animelab.services.network.http import VerificationRequired, source_http

logger = logging.getLogger("animelab.aniyomi.api_interpreter")

_GQL_VAR_DECL_RE = re.compile(r"\$([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(\[?[A-Za-z_][A-Za-z0-9_]*!?\]?!?)")
_MEDIA_URL_RE = re.compile(r"https?://[^\s\"'<>\\]+\.(?:m3u8|mp4|mpd|webm|mkv)(?:\?[^\s\"'<>\\]*)?", re.IGNORECASE)
_EMBED_URL_RE = re.compile(r"https?://[^\s\"'<>\\]+/(?:e|embed|v|f|play|player|stream|watch)/[^\s\"'<>\\]+", re.IGNORECASE)

_TITLE_FIELD_HINTS = ("title", "name", "romaji", "english", "native", "anime_name", "series_title", "label")
_ID_FIELD_HINTS = ("id", "_id", "uid", "anime_id", "media_id", "mal_id", "anilist_id", "tmdb_id")
_SLUG_FIELD_HINTS = ("slug", "url", "href", "path", "link", "permalink", "watch_slug", "anime_slug")
_IMAGE_FIELD_HINTS = (
    "image", "poster", "cover", "thumbnail", "thumb", "banner", "picture", "backdrop",
    "coverimage", "imageurl", "posterurl", "thumbnail_url", "img", "avatar",
)
_SYNOPSIS_FIELD_HINTS = ("description", "synopsis", "overview", "plot", "summary", "story", "about")
_GENRE_FIELD_HINTS = ("genres", "genre", "tags", "categories", "category")
_EPISODE_LIST_HINTS = ("episodes", "episode_list", "ep_list", "chapters", "items", "records", "results", "data", "media")
_VIDEO_FIELD_HINTS = ("video", "videos", "stream", "streams", "sources", "source", "file", "files", "url", "hls", "mp4", "embed", "iframe", "link", "links", "servers")


def evaluate_json_path(data: Any, expr: str) -> Any:
    """Evaluate a lightweight JSONPath/JMESPath-style expression on Python JSON data.

    Supported syntax:
      - Fallback pipes: `a.b | c.d`
      - Dot paths: `data.Page.media`
      - Index / wildcard brackets: `items[0].title`, `items[*].name`, `items[].name`
      - Recursive descent: `..media`
      - Optional leading `$.` or `$`
    """
    if not expr or data is None:
        return None
    if "|" in expr:
        for branch in expr.split("|"):
            val = evaluate_json_path(data, branch.strip())
            if val not in (None, "", [], {}):
                return val
        return None

    clean = expr.strip()
    if clean.startswith("$."):
        clean = clean[2:]
    elif clean.startswith("$"):
        clean = clean[1:]
    if not clean:
        return data

    def _walk(node: Any, tokens: List[str]) -> Any:
        if not tokens:
            return node
        tok = tokens[0]
        rest = tokens[1:]

        if tok.startswith(".."):
            key = tok[2:]
            matches: List[Any] = []
            _collect_recursive(node, key, matches)
            if not rest:
                return matches[0] if len(matches) == 1 else (matches or None)
            for cand in matches:
                out = _walk(cand, rest)
                if out not in (None, "", [], {}):
                    return out
            return None

        if tok in ("*", "[]", "[*]"):
            if isinstance(node, list):
                out_list = []
                for item in node:
                    sub = _walk(item, rest)
                    if sub is not None:
                        if isinstance(sub, list) and not rest:
                            out_list.extend(sub)
                        else:
                            out_list.append(sub)
                return out_list
            if isinstance(node, dict):
                return [_walk(v, rest) for v in node.values() if _walk(v, rest) is not None]
            return None

        idx_match = re.fullmatch(r"\[(-?\d+)\]", tok)
        if idx_match:
            idx = int(idx_match.group(1))
            if isinstance(node, list) and -len(node) <= idx < len(node):
                return _walk(node[idx], rest)
            return None

        if isinstance(node, dict) and tok in node:
            return _walk(node[tok], rest)
        if isinstance(node, list):
            collected = [_walk(item, tokens) for item in node]
            collected = [c for c in collected if c is not None]
            return collected or None
        return None

    tokens: List[str] = []
    i = 0
    n = len(clean)
    while i < n:
        if clean[i:i + 2] == "..":
            j = i + 2
            while j < n and clean[j] not in ".[":
                j += 1
            tokens.append(".." + clean[i + 2:j])
            i = j
        elif clean[i] == ".":
            i += 1
        elif clean[i] == "[":
            end = clean.find("]", i)
            if end == -1:
                break
            tokens.append(clean[i:end + 1])
            i = end + 1
        else:
            j = i
            while j < n and clean[j] not in ".[":
                j += 1
            tokens.append(clean[i:j])
            i = j

    return _walk(data, tokens)


def _collect_recursive(node: Any, key: str, out: List[Any], *, depth: int = 0) -> None:
    if depth > 12:
        return
    if isinstance(node, dict):
        if key in node:
            out.append(node[key])
        for v in node.values():
            _collect_recursive(v, key, out, depth=depth + 1)
    elif isinstance(node, list):
        for item in node[:60]:
            _collect_recursive(item, key, out, depth=depth + 1)


def normalize_graphql_query(raw_query: str) -> str:
    """Normalize a GraphQL query string extracted from Kotlin/DEX bytecode."""
    q = (raw_query or "").strip()
    if not q:
        return ""
    # Unwrap JSON-encoded GraphQL envelopes like '{"query":"query ..."}'
    if q.startswith("{") and '"query"' in q:
        try:
            parsed = json.loads(q)
            if isinstance(parsed, dict) and isinstance(parsed.get("query"), str):
                q = parsed["query"].strip()
        except Exception:
            m = re.search(r'"query"\s*:\s*"((?:\\.|[^"\\])+)"', q)
            if m:
                try:
                    q = json.loads(f'"{m.group(1)}"').strip()
                except Exception:
                    pass
    # Kotlin extensions frequently author GraphQL queries with %var and replace("%", "$")
    if "%" in q and "$" not in q and re.search(r"%[A-Za-z_][A-Za-z0-9_]*", q):
        q = re.sub(r"%([A-Za-z_][A-Za-z0-9_]*)", r"$\1", q)
    q = re.sub(r"\s+", " ", q).strip()
    if q.count("{") == 0 or q.count("{") != q.count("}"):
        return ""
    if not re.match(r"^(?:query|mutation|\{)", q, re.IGNORECASE):
        return ""
    return q


def extract_graphql_variables_spec(query: str) -> List[Tuple[str, str]]:
    """Return `(var_name, gql_type)` pairs declared in a GraphQL query header."""
    header = query.split("{", 1)[0]
    return [(m.group(1), m.group(2)) for m in _GQL_VAR_DECL_RE.finditer(header)]


def build_graphql_variables(query: str, *, operation: str = "popular", page: int = 1, search: str = "", item_id: Any = None, slug: str = "") -> Dict[str, Any]:
    """Bind standard GraphQL variables strictly to those declared in the query header."""
    variables: Dict[str, Any] = {}
    for var_name, var_type in extract_graphql_variables_spec(query):
        low = var_name.lower()
        tlow = var_type.lower()
        is_list = tlow.startswith("[")
        is_int = "int" in tlow
        is_bool = "bool" in tlow

        if low in ("page", "pagenumber", "p"):
            variables[var_name] = int(page)
        elif low in ("perpage", "limit", "count", "size", "first"):
            variables[var_name] = 24
        elif low in ("offset", "skip"):
            variables[var_name] = max(0, (int(page) - 1) * 24)
        elif low in ("search", "query", "keyword", "term", "q"):
            if search:
                variables[var_name] = search
        elif low in ("id", "mediaid", "animeid", "showid"):
            if item_id is not None and str(item_id).strip():
                if is_int:
                    try:
                        variables[var_name] = int(str(item_id).strip())
                    except ValueError:
                        pass
                else:
                    variables[var_name] = str(item_id).strip()
        elif low in ("slug", "url", "path"):
            if slug:
                variables[var_name] = slug
        elif low == "type" and "media" in tlow:
            variables[var_name] = "ANIME"
        elif low == "sort":
            if operation == "latest":
                val = "UPDATED_AT_DESC" if "media" in tlow else "LATEST"
            elif operation == "search":
                val = "SEARCH_MATCH" if "media" in tlow else "POPULARITY_DESC"
            else:
                val = "POPULARITY_DESC"
            variables[var_name] = [val] if is_list else val
        elif low in ("isadult", "nsfw", "adult") and is_bool:
            variables[var_name] = False
        elif tlow.endswith("!"):
            if is_int:
                variables[var_name] = 1
            elif is_bool:
                variables[var_name] = False
            elif is_list:
                variables[var_name] = []
            else:
                variables[var_name] = ""
    return variables


def extract_serial_descriptor_schemas(class_method_events: Dict[Tuple[str, str], List[Tuple[str, List[Tuple[str, Any]]]]]) -> Dict[str, List[str]]:
    """Extract `kotlinx.serialization` JSON field names from `PluginGeneratedSerialDescriptor` bytecode.

    Even under aggressive R8 minification, `kotlinx.serialization` must pass literal JSON
    property names to `PluginGeneratedSerialDescriptor.addElement(String, boolean)`.
    """
    all_fields: List[str] = []
    seen: set[str] = set()
    for (_, m_name), overloads in class_method_events.items():
        if m_name not in ("<clinit>", "<init>"):
            continue
        for _, events in overloads:
            last_str: Optional[str] = None
            in_descriptor = False
            for k, v in events:
                if k == "str":
                    last_str = v
                elif k == "call":
                    cc, mm, _ = v
                    if "PluginGeneratedSerialDescriptor" in cc:
                        in_descriptor = True
                        if mm == "addElement" and last_str:
                            field_name = last_str.strip()
                            if field_name and len(field_name) <= 64 and field_name not in seen:
                                seen.add(field_name)
                                all_fields.append(field_name)
                        last_str = None
                    elif in_descriptor and mm == "addElement" and last_str:
                        field_name = last_str.strip()
                        if field_name and len(field_name) <= 64 and field_name not in seen:
                            seen.add(field_name)
                            all_fields.append(field_name)
                        last_str = None

    grouped: Dict[str, List[str]] = {
        "list_keys": [],
        "id_keys": [],
        "slug_keys": [],
        "title_keys": [],
        "image_keys": [],
        "synopsis_keys": [],
        "genre_keys": [],
        "episode_keys": [],
        "video_keys": [],
    }
    for name in all_fields:
        low = name.lower()
        if low in _EPISODE_LIST_HINTS or low.endswith(("list", "items", "results", "records", "animes", "shows", "movies")):
            grouped["list_keys"].append(name)
        if low in _ID_FIELD_HINTS or low.endswith("_id") or low.endswith("id"):
            grouped["id_keys"].append(name)
        if low in _SLUG_FIELD_HINTS or "slug" in low or low.endswith("_url") or low.endswith("url"):
            grouped["slug_keys"].append(name)
        if low in _TITLE_FIELD_HINTS or "title" in low or low == "name":
            grouped["title_keys"].append(name)
        if any(h in low for h in _IMAGE_FIELD_HINTS):
            grouped["image_keys"].append(name)
        if any(h in low for h in _SYNOPSIS_FIELD_HINTS):
            grouped["synopsis_keys"].append(name)
        if any(h in low for h in _GENRE_FIELD_HINTS):
            grouped["genre_keys"].append(name)
        if "episode" in low or low in ("eps", "ep", "number", "ep_num"):
            grouped["episode_keys"].append(name)
        if low in _VIDEO_FIELD_HINTS or "stream" in low or "video" in low or "hls" in low or "mp4" in low:
            grouped["video_keys"].append(name)

    return {k: v[:16] for k, v in grouped.items() if v}


def _first_string(item: Dict[str, Any], keys: Iterable[str]) -> str:
    for key in keys:
        if key not in item:
            continue
        val = item.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
        if isinstance(val, dict):
            for sub in ("english", "romaji", "userPreferred", "native", "default", "large", "extraLarge", "medium", "original", "url", "src", "hq", "sm", "hd", "name", "text"):
                sv = val.get(sub)
                if isinstance(sv, str) and sv.strip():
                    return sv.strip()
            for sv in val.values():
                if isinstance(sv, str) and sv.strip():
                    return sv.strip()
    return ""


def _first_scalar(item: Dict[str, Any], keys: Iterable[str]) -> str:
    for key in keys:
        val = item.get(key)
        if isinstance(val, (str, int)) and str(val).strip():
            return str(val).strip()
    return ""


def _extract_genres(item: Dict[str, Any], extra_keys: Iterable[str] = ()) -> List[str]:
    for key in (*extra_keys, *_GENRE_FIELD_HINTS):
        val = item.get(key)
        if isinstance(val, list):
            out: List[str] = []
            for entry in val:
                if isinstance(entry, str) and entry.strip():
                    out.append(entry.strip())
                elif isinstance(entry, dict):
                    lbl = _first_string(entry, ("name", "title", "label", "genre"))
                    if lbl:
                        out.append(lbl)
            if out:
                return out[:12]
        elif isinstance(val, str) and val.strip():
            return [g.strip() for g in val.split(",") if g.strip()][:12]
    return []


def _find_best_object_list(payload: Any, preferred_keys: Iterable[str] = ()) -> List[Dict[str, Any]]:
    """Locate the primary list of catalog/episode dicts inside an arbitrary JSON response."""
    candidates: List[Tuple[int, List[Dict[str, Any]]]] = []
    pref_set = {k.lower() for k in preferred_keys}

    def _score_list(lst: List[Any], key_hint: str = "") -> Tuple[int, List[Dict[str, Any]]]:
        dicts = [x for x in lst if isinstance(x, dict)]
        if not dicts:
            return (-1, [])
        sample = dicts[:5]
        score = min(len(dicts), 40)
        if key_hint.lower() in pref_set:
            score += 40
        if key_hint.lower() in _EPISODE_LIST_HINTS:
            score += 25
        for d in sample:
            keys_low = {str(k).lower() for k in d}
            if keys_low & set(_TITLE_FIELD_HINTS):
                score += 20
            if keys_low & (set(_ID_FIELD_HINTS) | set(_SLUG_FIELD_HINTS)):
                score += 12
            if any(any(h in k for h in _IMAGE_FIELD_HINTS) for k in keys_low):
                score += 12
        return (score, dicts)

    def _visit(node: Any, key_hint: str = "", depth: int = 0) -> None:
        if depth > 6:
            return
        if isinstance(node, list):
            sc, dicts = _score_list(node, key_hint)
            if sc > 0:
                candidates.append((sc, dicts))
        elif isinstance(node, dict):
            for k, v in node.items():
                _visit(v, str(k), depth + 1)

    _visit(payload)
    if not candidates:
        return []
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    return candidates[0][1]


def _collect_media_urls(payload: Any) -> Tuple[List[str], List[str]]:
    """Walk an arbitrary JSON object and collect direct media URLs and embed URLs."""
    direct: List[str] = []
    embeds: List[str] = []
    seen_d: set[str] = set()
    seen_e: set[str] = set()

    def _scan_str(text: str) -> None:
        s = text.replace(r"\/", "/").strip()
        if not s.startswith(("http://", "https://")):
            return
        if _MEDIA_URL_RE.match(s) and s not in seen_d:
            seen_d.add(s)
            direct.append(s)
        elif _EMBED_URL_RE.match(s) and s not in seen_e:
            seen_e.add(s)
            embeds.append(s)

    def _walk(node: Any, depth: int = 0) -> None:
        if depth > 8:
            return
        if isinstance(node, str):
            _scan_str(node)
        elif isinstance(node, list):
            for item in node[:100]:
                _walk(item, depth + 1)
        elif isinstance(node, dict):
            for k, v in node.items():
                if isinstance(v, str) and v.startswith(("http://", "https://")):
                    low_k = str(k).lower()
                    if any(tok in low_k for tok in ("image", "poster", "thumb", "cover", "banner", "avatar", "icon", "sub", "vtt", "srt")):
                        continue
                    _scan_str(v)
                    if low_k in ("src", "file", "url", "video", "stream", "hls", "mp4", "link", "embed", "iframe") and v not in seen_d and v not in seen_e:
                        if any(ext in v.lower() for ext in (".m3u8", ".mp4", ".mpd", ".webm", ".mkv")):
                            seen_d.add(v)
                            direct.append(v)
                        else:
                            seen_e.add(v)
                            embeds.append(v)
                else:
                    _walk(v, depth + 1)

    _walk(payload)
    return direct, embeds


class ApiRecipeInterpreter:
    """Executes extracted REST JSON / GraphQL plans for Aniyomi/Anikku APKs in pure Python."""

    def __init__(self, container: Any, plan: Dict[str, Any]):
        self.container = container
        self.plan = plan or {}
        self.base_url = (container.base_url or "").rstrip("/")
        self.api_base_url = (self.plan.get("api_base_url") or self.base_url).rstrip("/")
        self.schema = self.plan.get("schema_fields") or {}
        self._item_cache: Dict[str, Dict[str, Any]] = {}

    def _json_headers(self, *, referer: Optional[str] = None) -> Dict[str, str]:
        base_headers = self.container._get_headers(referer=referer or (self.base_url + "/"))
        base_headers["Accept"] = "application/json, text/plain, */*"
        if self.base_url:
            base_headers["Origin"] = self.base_url
        return base_headers

    def _resolve_api_url(self, path_or_url: str, *, page: int = 1, query: str = "", item_id: str = "", slug: str = "") -> str:
        raw = (path_or_url or "").strip()
        if not raw:
            return ""
        raw = raw.replace("{page}", str(page))
        raw = raw.replace("{offset}", str(max(0, (page - 1) * 24)))
        raw = raw.replace("{query}", quote_plus(query))
        raw = raw.replace("{q}", quote_plus(query))
        raw = raw.replace("{id}", quote(str(item_id), safe=""))
        raw = raw.replace("{slug}", quote(str(slug), safe="/-_"))
        if raw.endswith(("?page=", "&page=", "?p=", "&p=")):
            raw += str(page)
        elif raw.endswith(("?offset=", "&offset=")):
            raw += str(max(0, (page - 1) * 24))
        elif query and raw.endswith(("=",)):
            raw += quote_plus(query)
        if raw.startswith(("http://", "https://")):
            return raw
        return urljoin(self.api_base_url + "/", raw.lstrip("/")) if raw.startswith("/") and urlparse(self.api_base_url).path not in ("", "/") else urljoin(self.api_base_url + "/", raw)

    async def _request_json(
        self,
        url: str,
        *,
        method: str = "GET",
        json_body: Optional[Dict[str, Any]] = None,
        timeout: float = 15.0,
    ) -> Any:
        headers = self._json_headers()
        if json_body is not None:
            headers["Content-Type"] = "application/json"
        async with source_http.async_client(headers=headers, timeout=timeout) as client:
            resp = await client.request(
                method.upper(),
                url,
                json=json_body,
                retry_safe=method.upper() == "POST",
            )
            resp.raise_for_status()
            text = resp.text.strip()
            if not text:
                return {}
            try:
                return resp.json()
            except Exception:
                # Some endpoints wrap JSON in a JS/HTML response; try extracting JSON object/array
                if text.startswith(("{", "[")):
                    return json.loads(text)
                raise ValueError("API endpoint did not return JSON")

    async def _execute_graphql(
        self,
        operation: str,
        *,
        page: int = 1,
        query: str = "",
        item_id: Any = None,
        slug: str = "",
    ) -> Any:
        endpoint = self.plan.get("graphql_endpoint") or ""
        gql_queries = self.plan.get("graphql_queries") or {}
        raw_query = (
            gql_queries.get(operation)
            or (gql_queries.get("popular") if operation in ("latest", "search") else "")
            or next((v for v in gql_queries.values() if isinstance(v, str) and v.strip()), "")
        )
        if not endpoint or not raw_query:
            return None
        normalized = normalize_graphql_query(raw_query)
        if not normalized:
            return None
        variables = build_graphql_variables(
            normalized,
            operation=operation,
            page=page,
            search=query,
            item_id=item_id,
            slug=slug,
        )
        payload = {"query": normalized, "variables": variables}
        data = await self._request_json(endpoint, method="POST", json_body=payload)
        if isinstance(data, dict) and data.get("data") is not None:
            return data["data"]
        return data

    def _item_to_anime_result(self, item: Dict[str, Any]) -> Optional[AnimeResult]:
        title_keys = list(dict.fromkeys([*(self.schema.get("title_keys") or []), *_TITLE_FIELD_HINTS]))
        id_keys = list(dict.fromkeys([*(self.schema.get("id_keys") or []), *_ID_FIELD_HINTS]))
        slug_keys = list(dict.fromkeys([*(self.schema.get("slug_keys") or []), *_SLUG_FIELD_HINTS]))
        image_keys = list(dict.fromkeys([*(self.schema.get("image_keys") or []), *_IMAGE_FIELD_HINTS]))

        title = _first_string(item, title_keys)
        if not title:
            return None
        raw_id = _first_scalar(item, id_keys)
        raw_slug = _first_string(item, slug_keys)
        image = _first_string(item, image_keys)
        if image and not image.startswith(("http://", "https://", "data:")):
            image = urljoin(self.base_url + "/", image)

        detail_tpl = self.plan.get("detail_path") or ""
        ident = raw_slug or raw_id
        if raw_slug.startswith(("http://", "https://")):
            item_url = raw_slug
        elif raw_slug.startswith("/"):
            item_url = urljoin(self.base_url + "/", raw_slug)
        elif detail_tpl and ident:
            if "{id}" in detail_tpl or "{slug}" in detail_tpl:
                item_url = self._resolve_api_url(detail_tpl, item_id=raw_id or raw_slug, slug=raw_slug or raw_id)
            elif detail_tpl.endswith(("=", "/")):
                item_url = self._resolve_api_url(detail_tpl + quote(str(ident), safe="/-_"))
            else:
                item_url = self._resolve_api_url(detail_tpl.rstrip("/") + "/" + quote(str(ident), safe="/-_"))
        elif raw_slug:
            item_url = urljoin(self.base_url + "/", raw_slug.lstrip("/"))
        elif raw_id:
            item_url = urljoin(self.base_url + "/", f"anime/{raw_id}")
        else:
            return None

        if len(self._item_cache) >= 2000:
            self._item_cache.pop(next(iter(self._item_cache)))
        self._item_cache[item_url] = {
            "raw": item,
            "id": raw_id,
            "slug": raw_slug,
            "title": title,
            "image": image,
        }

        return AnimeResult(
            id=hashlib.sha256(f"{self.container.pkg}:{item_url}".encode()).hexdigest()[:16],
            title=title,
            imageUrl=image,
            url=item_url,
            genres=_extract_genres(item, self.schema.get("genre_keys") or ()),
            source=self.container.pkg,
        )

    async def fetch_listing(self, operation: str, *, page: int = 1, query: str = "") -> List[AnimeResult]:
        data = None
        if self.plan.get("kind") == "graphql" or self.plan.get("graphql_endpoint"):
            try:
                data = await self._execute_graphql(operation, page=page, query=query)
            except VerificationRequired:
                raise
            except Exception as exc:
                logger.debug("[api_interpreter:%s] GraphQL %s failed: %s", self.container.name, operation, exc)

        if data is None:
            path = (
                self.plan.get(f"{operation}_path")
                or (self.plan.get("popular_path") if operation == "latest" else "")
            )
            if not path:
                raise APIOnlyExtensionError(
                    "Cette extension Anikku requiert le runtime natif Android ou un runtime JVM Desktop."
                )
            url = self._resolve_api_url(path, page=page, query=query)
            method = str(self.plan.get(f"{operation}_method") or "GET").upper()
            body = None
            if method == "POST":
                body = {"query": query, "page": page} if operation == "search" else {"page": page}
            data = await self._request_json(url, method=method, json_body=body)

        rows = _find_best_object_list(data, self.schema.get("list_keys") or ())
        results: List[AnimeResult] = []
        seen: set[str] = set()
        for row in rows:
            mapped = self._item_to_anime_result(row)
            if mapped and mapped.url not in seen:
                seen.add(mapped.url)
                results.append(mapped)
        return results

    async def fetch_detail(self, anime_url: str) -> AnimeDetail:
        cached = self._item_cache.get(anime_url) or {}
        raw_id = str(cached.get("id") or "")
        raw_slug = str(cached.get("slug") or "")
        if not raw_id:
            m_id = re.search(r"/(\d+)(?:/|$|\?)", anime_url)
            if m_id:
                raw_id = m_id.group(1)
        if not raw_slug:
            raw_slug = urlparse(anime_url).path.strip("/")

        detail_data: Any = None
        if self.plan.get("graphql_endpoint") and (self.plan.get("graphql_queries") or {}).get("detail"):
            try:
                detail_data = await self._execute_graphql("detail", item_id=raw_id, slug=raw_slug)
            except VerificationRequired:
                raise
            except Exception:
                detail_data = None

        if detail_data is None:
            detail_path = self.plan.get("detail_path") or ""
            target = self._resolve_api_url(detail_path, item_id=raw_id, slug=raw_slug) if detail_path else anime_url
            if target:
                try:
                    detail_data = await self._request_json(target, method="GET")
                except VerificationRequired:
                    raise
                except Exception:
                    detail_data = None

        obj: Dict[str, Any] = {}
        if isinstance(detail_data, dict):
            # Unwrap single-key GraphQL/REST envelopes like {"Media": {...}} or {"data": {...}}
            cur: Any = detail_data
            for _ in range(3):
                if isinstance(cur, dict) and len(cur) == 1:
                    only_val = next(iter(cur.values()))
                    if isinstance(only_val, dict):
                        cur = only_val
                        continue
                break
            if isinstance(cur, dict):
                obj = cur
        if not obj and isinstance(cached.get("raw"), dict):
            obj = cached["raw"]

        title_keys = list(dict.fromkeys([*(self.schema.get("title_keys") or []), *_TITLE_FIELD_HINTS]))
        image_keys = list(dict.fromkeys([*(self.schema.get("image_keys") or []), *_IMAGE_FIELD_HINTS]))
        syn_keys = list(dict.fromkeys([*(self.schema.get("synopsis_keys") or []), *_SYNOPSIS_FIELD_HINTS]))

        title = _first_string(obj, title_keys) or str(cached.get("title") or anime_url)
        image = _first_string(obj, image_keys) or str(cached.get("image") or "")
        if image and not image.startswith(("http://", "https://", "data:")):
            image = urljoin(self.base_url + "/", image)
        synopsis = _first_string(obj, syn_keys)
        genres = _extract_genres(obj, self.schema.get("genre_keys") or ())

        ep_rows: List[Dict[str, Any]] = []
        episodes_path = self.plan.get("episodes_path") or ""
        if episodes_path and (raw_id or raw_slug):
            try:
                ep_payload = await self._request_json(
                    self._resolve_api_url(episodes_path, item_id=raw_id, slug=raw_slug),
                    method="GET",
                )
                ep_rows = _find_best_object_list(ep_payload, self.schema.get("episode_keys") or ())
            except VerificationRequired:
                raise
            except Exception:
                ep_rows = []

        if not ep_rows and detail_data is not None:
            for ep_key in (*(self.schema.get("episode_keys") or ()), "episodes", "streamingEpisodes", "episode_list", "records"):
                val = evaluate_json_path(detail_data, f"..{ep_key}")
                if isinstance(val, list) and val and isinstance(val[0], dict):
                    ep_rows = val
                    break

        episodes: List[Episode] = []
        video_tpl = self.plan.get("video_path") or ""
        for idx, row in enumerate(ep_rows, 1):
            ep_title = _first_string(row, ("title", "name", "episode_name", "label")) or f"Épisode {idx}"
            ep_num_raw = _first_scalar(row, ("number", "episode_number", "ep_num", "episode", "num"))
            try:
                ep_num = int(float(ep_num_raw)) if ep_num_raw else idx
            except ValueError:
                ep_num = idx
            ep_id = _first_scalar(row, ("id", "episode_id", "ep_id", "slug"))
            ep_url = _first_string(row, ("url", "link", "href", "video_url", "stream_url", "file"))
            if not ep_url and video_tpl and (ep_id or raw_id):
                ep_url = self._resolve_api_url(video_tpl, item_id=ep_id or raw_id, slug=ep_id or raw_slug)
            elif ep_url and not ep_url.startswith(("http://", "https://")):
                ep_url = urljoin(self.base_url + "/", ep_url)
            if not ep_url:
                continue
            thumb = _first_string(row, ("thumbnail", "thumb", "image", "still_path", "preview"))
            episodes.append(
                Episode(
                    number=ep_num,
                    title=ep_title,
                    playerUrl=ep_url,
                    downloadPageUrl=ep_url,
                    thumbnailUrl=thumb or None,
                )
            )

        return AnimeDetail(
            title=title,
            url=anime_url,
            source=self.container.pkg,
            imageUrl=image,
            synopsis=synopsis,
            genres=genres,
            episodes=episodes,
        )

    async def fetch_episode_sources(self, episode_url: str) -> List[Dict[str, Any]]:
        direct_urls: List[str] = []
        embed_urls: List[str] = []

        if _MEDIA_URL_RE.match(episode_url):
            direct_urls.append(episode_url)
        else:
            try:
                payload = await self._request_json(episode_url, method="GET")
                d_urls, e_urls = _collect_media_urls(payload)
                direct_urls.extend(d_urls)
                embed_urls.extend(e_urls)
            except VerificationRequired:
                raise
            except Exception:
                # Episode URL may be an HTML player page; let container fallback try HTML embeds
                return []

        results: List[Dict[str, Any]] = []
        seen: set[str] = set()
        for url in direct_urls:
            if url in seen:
                continue
            seen.add(url)
            results.append({
                "url": url,
                "label": "Direct",
                "quality": "auto",
                "is_hls": ".m3u8" in url.lower(),
                "referer": self.base_url + "/",
            })
        for url in embed_urls:
            if url in seen:
                continue
            seen.add(url)
            results.append({
                "url": url,
                "label": urlparse(url).hostname or "Embed",
                "quality": "auto",
                "is_hls": False,
                "referer": self.base_url + "/",
            })
        return results
