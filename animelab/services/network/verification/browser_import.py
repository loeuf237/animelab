"""Opt-in, domain-scoped cookie import from compatible desktop browsers or cookies.txt.

Never reads or logs unrelated site cookies, respects the Settings toggle
`importBrowserCookies`, and never returns cookie values to callers.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import time
from typing import Iterable


MAX_COOKIES_FILE_BYTES = 2 * 1024 * 1024
_WEBKIT_EPOCH_OFFSET = 11644473600  # seconds between 1601-01-01 and 1970-01-01

_BROWSER_LABELS = {
    "firefox": "Firefox",
    "chrome": "Google Chrome",
    "chromium": "Chromium",
    "brave": "Brave",
    "edge": "Microsoft Edge",
    "vivaldi": "Vivaldi",
    "opera": "Opera",
}


class _CapturingYtdlpLogger:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def debug(self, msg: str) -> None:
        pass

    def info(self, msg: str) -> None:
        pass

    def warning(self, msg: str) -> None:
        self.warnings.append(str(msg))

    def error(self, msg: str) -> None:
        self.errors.append(str(msg))


def _candidate_profile_paths() -> dict[str, list[Path]]:
    home = Path.home()
    if os.name == "nt":
        appdata = Path(os.getenv("APPDATA") or (home / "AppData" / "Roaming"))
        local = Path(os.getenv("LOCALAPPDATA") or (home / "AppData" / "Local"))
        return {
            "firefox": [appdata / "Mozilla" / "Firefox" / "Profiles"],
            "chrome": [local / "Google" / "Chrome" / "User Data"],
            "chromium": [local / "Chromium" / "User Data"],
            "brave": [local / "BraveSoftware" / "Brave-Browser" / "User Data"],
            "edge": [local / "Microsoft" / "Edge" / "User Data"],
            "vivaldi": [local / "Vivaldi" / "User Data"],
            "opera": [appdata / "Opera Software" / "Opera Stable"],
        }
    if sys.platform == "darwin":
        support = home / "Library" / "Application Support"
        return {
            "firefox": [support / "Firefox" / "Profiles"],
            "chrome": [support / "Google" / "Chrome"],
            "chromium": [support / "Chromium"],
            "brave": [support / "BraveSoftware" / "Brave-Browser"],
            "edge": [support / "Microsoft Edge"],
            "vivaldi": [support / "Vivaldi"],
            "opera": [support / "com.operasoftware.Opera"],
        }
    cfg = Path(os.getenv("XDG_CONFIG_HOME") or (home / ".config"))
    return {
        "firefox": [
            home / ".mozilla" / "firefox",
            home / "snap" / "firefox" / "common" / ".mozilla" / "firefox",
            home / ".var" / "app" / "org.mozilla.firefox" / ".mozilla" / "firefox",
        ],
        "chrome": [
            cfg / "google-chrome",
            home / ".var" / "app" / "com.google.Chrome" / "config" / "google-chrome",
        ],
        "chromium": [
            cfg / "chromium",
            home / "snap" / "chromium" / "common" / "chromium",
            home / ".var" / "app" / "org.chromium.Chromium" / "config" / "chromium",
        ],
        "brave": [
            cfg / "BraveSoftware" / "Brave-Browser",
            home / ".var" / "app" / "com.brave.Browser" / "config" / "BraveSoftware" / "Brave-Browser",
        ],
        "edge": [
            cfg / "microsoft-edge",
            home / ".var" / "app" / "com.microsoft.Edge" / "config" / "microsoft-edge",
        ],
        "vivaldi": [cfg / "vivaldi"],
        "opera": [cfg / "opera"],
    }


def _chromium_profile_display_name(profile_dir: Path) -> str:
    prefs = profile_dir / "Preferences"
    try:
        data = json.loads(prefs.read_text(encoding="utf-8", errors="ignore"))
        name = str(((data.get("profile") or {}).get("name")) or "").strip()
        if name:
            return name
    except Exception:
        pass
    return profile_dir.name


def _discover_profiles_for_dir(browser_id: str, base_dir: Path) -> list[dict]:
    if not base_dir.is_dir():
        return []
    found: list[dict] = []
    seen: set[str] = set()
    if browser_id == "firefox":
        try:
            for entry in sorted(base_dir.iterdir(), key=lambda p: p.name.lower()):
                if entry.is_dir() and (entry / "cookies.sqlite").is_file():
                    if entry.name not in seen:
                        seen.add(entry.name)
                        found.append({"id": entry.name, "name": entry.name})
        except OSError:
            pass
        return found

    # Chromium-family browsers store Cookies at <profile>/Cookies or <profile>/Network/Cookies
    if (base_dir / "Cookies").is_file() or (base_dir / "Network" / "Cookies").is_file():
        return [{"id": "", "name": "Default"}]
    try:
        for entry in sorted(base_dir.iterdir(), key=lambda p: (p.name != "Default", p.name.lower())):
            if not entry.is_dir():
                continue
            if (entry / "Cookies").is_file() or (entry / "Network" / "Cookies").is_file():
                if entry.name not in seen:
                    seen.add(entry.name)
                    label = _chromium_profile_display_name(entry)
                    display = f"{label} ({entry.name})" if label.lower() != entry.name.lower() else entry.name
                    found.append({"id": entry.name, "name": display})
    except OSError:
        pass
    return found


def detect_cookie_browsers() -> list[dict]:
    """Return compatible desktop browsers with real cookie databases & discovered profiles."""
    paths = _candidate_profile_paths()
    result: list[dict] = []
    for browser_id, label in _BROWSER_LABELS.items():
        profiles: list[dict] = []
        for candidate in paths.get(browser_id, []):
            profiles.extend(_discover_profiles_for_dir(browser_id, candidate))
            if profiles:
                break
        result.append(
            {
                "id": browser_id,
                "name": label,
                "available": bool(profiles),
                "profiles": profiles,
            }
        )
    return result


def parse_browser_spec(spec: str, explicit_profile: str | None = None) -> tuple[str, str | None]:
    raw = (spec or "").strip()
    browser_part, _, inline_profile = raw.partition(":")
    browser_id = browser_part.strip().lower()
    profile = (explicit_profile if explicit_profile is not None else inline_profile).strip() or None
    return browser_id, profile


def _normalize_expiry(expires: object) -> int | None:
    if expires is None:
        return None
    try:
        exp_val = float(expires)
    except (TypeError, ValueError):
        return None
    if exp_val <= 0:
        return None
    # Chromium raw WebKit microsecond timestamps (> 10^11) since 1601-01-01
    if exp_val > 10**11:
        exp_val = (exp_val / 1_000_000.0) - _WEBKIT_EPOCH_OFFSET
    return int(exp_val) if exp_val > 0 else None


def _apex_of(host: str) -> str:
    parts = [p for p in host.strip(".").lower().split(".") if p]
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return ".".join(parts)


def _cookie_matches_domains(cookie_domain: str, allowed_domains: set[str]) -> bool:
    raw = (cookie_domain or "").strip().lower()
    clean = raw.lstrip(".")
    if not clean:
        return False
    allowed = {d.strip().lower().lstrip(".") for d in allowed_domains if d and d.strip()}
    if not allowed:
        return False
    for target in allowed:
        if clean == target:
            return True
        # A parent wildcard cookie (e.g. ".youtube.com") applies to its subdomains ("www.youtube.com").
        if raw.startswith(".") and target.endswith("." + clean):
            return True
        # A specific subdomain target (e.g. "m.youtube.com") matches when its base is in allowed.
        if clean.endswith("." + target) and target != "google.com":
            return True
    return False


def _sanitize_cookie_text(value: str) -> bool:
    return isinstance(value, str) and not any(ch in value for ch in "\x00\r\n")


def _apply_cookies(cookies: Iterable[dict], transport, allowed_domains: set[str]) -> dict:
    now = time.time()
    imported = 0
    matched_domains: set[str] = set()
    touched_states: dict[str, object] = {}

    for item in cookies:
        raw_domain = str(item.get("domain") or "").strip().lower()
        name = item.get("name")
        value = item.get("value")
        path = str(item.get("path") or "/")
        if not _cookie_matches_domains(raw_domain, allowed_domains):
            continue
        if not name or not _sanitize_cookie_text(name) or not _sanitize_cookie_text(value) or not _sanitize_cookie_text(path):
            continue
        if not path.startswith("/"):
            path = "/"
        exp_int = _normalize_expiry(item.get("expires"))
        if exp_int is not None and exp_int <= now:
            continue

        host = raw_domain.lstrip(".")
        target_hosts = {host}
        if raw_domain.startswith("."):
            clean_apex = _apex_of(host)
            for allowed_d in allowed_domains:
                ad = allowed_d.strip().lower().lstrip(".")
                if ad and (ad == host or ad.endswith("." + host) or _apex_of(ad) == clean_apex):
                    target_hosts.add(ad)
        for target_host in target_hosts:
            state = transport.state("https://" + target_host)
            cookie = transport.cookie(
                raw_domain,
                name,
                value,
                path=path,
                secure=bool(item.get("secure", True)),
                expires=exp_int,
            )
            if item.get("httpOnly"):
                cookie.set_nonstandard_attr("HttpOnly", None)
            with state.condition:
                state.cookies.set_cookie(cookie)
            touched_states[state.domain] = state
        matched_domains.add(host)
        imported += 1

    for state in touched_states.values():
        with state.condition:
            if imported > 0:
                state.blocked_url = None
                state.last_error = None
                state.generation += 1
        try:
            transport._save(state)
        except Exception:
            pass

    return {"imported": imported, "domains": sorted(matched_domains), "touchedDomains": sorted(touched_states.keys())}


def import_from_browser(
    browser_name: str,
    transport,
    allowed_domains: set[str],
    *,
    profile: str | None = None,
) -> dict:
    """Import domain-scoped cookies from a compatible installed desktop browser via yt-dlp."""
    clean_browser, resolved_profile = parse_browser_spec(browser_name, profile)
    if clean_browser not in _BROWSER_LABELS:
        raise ValueError(f"Navigateur non pris en charge : {browser_name}")
    try:
        from yt_dlp.cookies import extract_cookies_from_browser
    except ImportError as exc:
        raise ValueError("Le module d’import de cookies navigateur (yt-dlp) est indisponible.") from exc

    cap_logger = _CapturingYtdlpLogger()
    try:
        jar = extract_cookies_from_browser(clean_browser, profile=resolved_profile, logger=cap_logger)
    except Exception as exc:
        msg = str(exc)
        low = msg.lower()
        if "could not copy" in low or "database is locked" in low or "busy" in low:
            raise ValueError(
                f"Impossible de lire la base de cookies de {_BROWSER_LABELS[clean_browser]} : "
                "fermez ce navigateur ou utilisez l’import cookies.txt."
            ) from exc
        if "decrypt" in low or "keyring" in low or "secretstorage" in low or "dpapi" in low or "app-bound" in low or "keychain" in low:
            raise ValueError(
                f"Le système empêche le déchiffrement des cookies de {_BROWSER_LABELS[clean_browser]}. "
                "Essayez Firefox ou importez un fichier cookies.txt."
            ) from exc
        raise ValueError(
            f"Import impossible depuis {_BROWSER_LABELS[clean_browser]} ({msg[:180]}). "
            "Essayez Firefox ou importez un fichier cookies.txt."
        ) from exc

    if cap_logger.errors:
        joined = " ; ".join(cap_logger.errors)
        low = joined.lower()
        if "secretstorage" in low or "keyring" in low or "decrypt" in low or "dpapi" in low or "app-bound" in low:
            raise ValueError(
                f"Déchiffrement des cookies impossible pour {_BROWSER_LABELS[clean_browser]} ({joined[:160]}). "
                "Essayez Firefox ou importez un fichier cookies.txt."
            )

    records = [
        {
            "domain": c.domain,
            "name": c.name,
            "value": c.value,
            "path": c.path,
            "secure": bool(c.secure),
            "expires": c.expires,
            "httpOnly": bool(c.has_nonstandard_attr("HttpOnly") or c.has_nonstandard_attr("httponly")),
        }
        for c in jar
    ]
    summary = _apply_cookies(records, transport, allowed_domains)
    return {
        "browser": f"{clean_browser}:{resolved_profile}" if resolved_profile else clean_browser,
        **summary,
    }


def import_from_netscape_file(content: str, transport, allowed_domains: set[str]) -> dict:
    """Import domain-scoped cookies from a Netscape cookies.txt string."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Le fichier cookies.txt est vide.")
    if len(content.encode("utf-8", errors="ignore")) > MAX_COOKIES_FILE_BYTES:
        raise ValueError("Le fichier cookies.txt dépasse 2 Mo.")

    records: list[dict] = []
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        http_only = False
        if line.startswith("#HttpOnly_"):
            http_only = True
            line = line[len("#HttpOnly_"):]
        elif line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 7:
            continue
        domain, _include_subdomains, path, secure_flag, expires_raw, name, value = parts[:7]
        records.append(
            {
                "domain": domain,
                "path": path or "/",
                "secure": secure_flag.strip().upper() == "TRUE",
                "expires": expires_raw.strip(),
                "name": name,
                "value": value,
                "httpOnly": http_only,
            }
        )

    if not records:
        raise ValueError("Aucun cookie valide au format Netscape trouvé dans ce fichier.")
    return _apply_cookies(records, transport, allowed_domains)


def clear_engine_cookies(transport) -> int:
    """Clear stored cookies across all known source domains in `transport`."""
    cleared = 0
    with transport._lock:
        states = list(transport._domains.values())
    for state in states:
        with state.condition:
            if len(state.cookies):
                cleared += len(state.cookies)
                state.cookies.clear()
                try:
                    transport._save(state)
                except Exception:
                    pass
    return cleared
