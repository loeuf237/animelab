"""Isolated Edge WebView2 verification window for desktop Windows.

Opens a dedicated WinForms Form hosting a separate Microsoft Edge WebView2
control backed by a fresh per-job UserDataFolder so verification cookies,
storage and navigation stay completely isolated from AnimeLab's main window
while capturing all cookies (including HttpOnly clearance cookies) via
CoreWebView2CookieManager.
"""

from __future__ import annotations

import ctypes
from email.utils import parsedate_to_datetime
import logging
import os
from pathlib import Path
import shutil
import threading
import time
from urllib.parse import urlsplit
import uuid
import webbrowser

from animelab.core.config import settings

logger = logging.getLogger('animelab.desktop.windows_webview')

_CLEARANCE_NAMES = frozenset({
    'cf_clearance',
    'ddg_clearance',
    '__ddg2_',
    'sucuri_cloudproxy',
    'datadome',
    'reese84',
    '_abck',
})
_CHALLENGE_TITLES = (
    'just a moment',
    'attention required',
    'checking your browser',
    'ddos-guard',
    'un instant',
    'vérification',
    'verification',
    'cloudflare',
    'please wait',
    'access denied',
    'one more step',
    'security check',
    'verify you are human',
    'robot check',
    'bot verification',
    'captcha',
    'ddos protection',
    '403 forbidden',
    '503 service',
)
_LOGIN_OR_CONSENT_TITLES = (
    'sign in',
    'log in',
    'login',
    'connexion',
    'se connecter',
    'authenticate',
    'before you continue',
    "avant d'accéder",
    'consent',
)
_CHALLENGE_URL_MARKERS = (
    '/cdn-cgi/',
    '/challenge',
    '/captcha',
    '/ddos',
    '/bot-check',
    '/security-check',
    '/verify',
    '/blocked',
)
_AUTH_URL_MARKERS = (
    '/login',
    '/log-in',
    '/signin',
    '/sign-in',
    '/servicelogin',
    '/auth/',
    '/oauth',
    '/sso',
    '/accounts/',
    '/account/login',
    '/consent',
    '/age-gate',
    '/agecheck',
)
_AUTH_SUBDOMAIN_PREFIXES = (
    'accounts.',
    'account.',
    'login.',
    'signin.',
    'sign-in.',
    'auth.',
    'oauth.',
    'sso.',
    'id.',
    'passport.',
    'consent.',
)
_NOISE_COOKIE_EXACT = frozenset({
    '_ga',
    '_gid',
    '_gat',
    '_fbp',
    '__cf_bm',
    '__ddg1_',
    'pref',
    'consent',
    'socs',
    'xsrf-token',
    'csrftoken',
    'csrf_token',
    'phpsessid',
})
_NOISE_COOKIE_PREFIXES = (
    '_ga_',
    '_gat_',
    '_ym_',
    'cf_chl_',
    'euconsent',
    'didomi',
    'optanon',
    'cookieconsent',
)


def same_or_subdomain(base_url: str, candidate_url: str | None) -> bool:
    base_host = (urlsplit(base_url or '').hostname or '').lower()
    cand_host = (urlsplit(candidate_url or '').hostname or '').lower()
    if not base_host or not cand_host:
        return False
    base_apex = '.'.join(base_host.split('.')[-2:])
    return cand_host == base_host or cand_host == base_apex or cand_host.endswith('.' + base_apex)


def _is_auth_subdomain(host: str) -> bool:
    clean = (host or '').strip().lower()
    return bool(clean) and any(clean.startswith(prefix) for prefix in _AUTH_SUBDOMAIN_PREFIXES)


def is_blank_or_loading_title(title: str | None) -> bool:
    low = (title or '').strip().lower()
    return not low or low == 'about:blank' or low.startswith(('http://', 'https://'))


def is_explicit_challenge_title(title: str | None) -> bool:
    low = (title or '').strip().lower()
    if is_blank_or_loading_title(low):
        return False
    return any(marker in low for marker in _CHALLENGE_TITLES)


def is_login_or_consent_title(title: str | None) -> bool:
    low = (title or '').strip().lower()
    if is_blank_or_loading_title(low):
        return False
    return any(marker in low for marker in _LOGIN_OR_CONSENT_TITLES)


def is_challenge_url(url: str | None) -> bool:
    parsed = urlsplit(url or '')
    path_and_query = f'{parsed.path or ""}?{parsed.query or ""}'.lower()
    return any(marker in path_and_query for marker in _CHALLENGE_URL_MARKERS)


def is_auth_or_consent_url(url: str | None) -> bool:
    parsed = urlsplit(url or '')
    host = (parsed.hostname or '').lower()
    if any(host.startswith(prefix) for prefix in _AUTH_SUBDOMAIN_PREFIXES):
        return True
    path = (parsed.path or '').lower()
    return any(marker in path for marker in _AUTH_URL_MARKERS)


def is_challenge_title(title: str | None) -> bool:
    return is_blank_or_loading_title(title) or is_explicit_challenge_title(title)


def _cookie_value_map(records: list[dict]) -> dict[tuple[str, str, str], str]:
    out: dict[tuple[str, str, str], str] = {}
    for item in records or []:
        name = str(item.get('name') or '').strip()
        if not name:
            continue
        domain = str(item.get('domain') or '').strip().lower().lstrip('.')
        path = str(item.get('path') or '/')
        out[(domain, path, name)] = str(item.get('value') or '')
    return out


def _is_noise_cookie(name: str) -> bool:
    low = (name or '').strip().lower()
    if not low:
        return True
    return low in _NOISE_COOKIE_EXACT or any(low.startswith(prefix) for prefix in _NOISE_COOKIE_PREFIXES)


def _has_fresh_cookie_in_set(
    initial_values: dict[tuple[str, str, str], str],
    records: list[dict],
    allowed_names: frozenset[str],
) -> bool:
    initial_by_name: dict[str, set[str]] = {}
    for (_dom, _path, name), val in initial_values.items():
        if name in allowed_names and val.strip():
            initial_by_name.setdefault(name, set()).add(val)
    for item in records:
        name = str(item.get('name') or '').strip()
        value = str(item.get('value') or '').strip()
        if name not in allowed_names or not value:
            continue
        if value not in initial_by_name.get(name, set()):
            return True
    return False


def _has_meaningful_cookie_change(
    initial_values: dict[tuple[str, str, str], str],
    records: list[dict],
) -> bool:
    for key, val in _cookie_value_map(records).items():
        if _is_noise_cookie(key[2]) or not val.strip():
            continue
        if initial_values.get(key) != val:
            return True
    return False


def evaluate_auto_close(
    target_url: str,
    cur_url: str | None,
    cur_title: str | None,
    initial_values: dict[tuple[str, str, str], str],
    records: list[dict],
    saw_challenge: bool,
    *,
    requires_auth: bool = False,
    auth_cookies: frozenset[str] | set[str] | tuple[str, ...] = (),
) -> tuple[bool, bool]:
    """Return (should_auto_close, updated_saw_challenge)."""
    if not same_or_subdomain(target_url, cur_url):
        return False, saw_challenge
    if is_explicit_challenge_title(cur_title) or is_challenge_url(cur_url):
        return False, True
    if is_blank_or_loading_title(cur_title) or is_login_or_consent_title(cur_title) or is_auth_or_consent_url(cur_url):
        return False, saw_challenge
    target_host = (urlsplit(target_url or '').hostname or '').lower()
    auth_cookie_set = frozenset(str(c).strip() for c in auth_cookies if str(c).strip())
    if auth_cookie_set:
        return _has_fresh_cookie_in_set(initial_values, records, auth_cookie_set), saw_challenge
    if requires_auth or _is_auth_subdomain(target_host):
        return False, saw_challenge
    if _has_fresh_cookie_in_set(initial_values, records, _CLEARANCE_NAMES):
        return True, saw_challenge
    if saw_challenge and _has_meaningful_cookie_change(initial_values, records):
        return True, saw_challenge
    return False, saw_challenge


def is_allowed_verification_url(candidate_url: str | None) -> bool:
    parsed = urlsplit(str(candidate_url or '').strip())
    if parsed.scheme not in ('http', 'https'):
        return False
    host = (parsed.hostname or '').lower()
    if not host or host in ('127.0.0.1', 'localhost', '::1') or parsed.username or parsed.password:
        return False
    return True


def _parse_cookie_expires(cookie, culture_en_us=None) -> float | None:
    try:
        if getattr(cookie, 'IsSession', False):
            return None
        expires = getattr(cookie, 'Expires', None)
        if expires is None:
            return None
        year = getattr(expires, 'Year', None)
        if isinstance(year, int) and (year <= 1970 or year >= 9999):
            return None
        if hasattr(expires, 'ToString') and culture_en_us is not None:
            formatted = expires.ToString('r', culture_en_us)
            ts = parsedate_to_datetime(str(formatted)).timestamp()
            return ts if ts > 0 else None
        if isinstance(expires, (int, float)):
            return float(expires) if expires > 0 else None
    except Exception:
        return None
    return None


def serialize_webview2_cookie(cookie, default_domain: str = '', culture_en_us=None) -> dict | None:
    try:
        name = str(getattr(cookie, 'Name', '') or '')
        value = str(getattr(cookie, 'Value', '') or '')
        domain = str(getattr(cookie, 'Domain', '') or default_domain or '')
        path = str(getattr(cookie, 'Path', '') or '/')
        secure = bool(getattr(cookie, 'IsSecure', True))
        http_only = bool(getattr(cookie, 'IsHttpOnly', False))
        raw_same_site = str(getattr(cookie, 'SameSite', '') or '').strip().lower()
    except Exception:
        return None
    if not name:
        return None
    same_site = None
    if 'strict' in raw_same_site:
        same_site = 'Strict'
    elif 'lax' in raw_same_site:
        same_site = 'Lax'
    return {
        'name': name,
        'value': value,
        'domain': domain,
        'path': path,
        'secure': secure,
        'httpOnly': http_only,
        'expires': _parse_cookie_expires(cookie, culture_en_us=culture_en_us),
        'sameSite': same_site,
    }


def _cleanup_stale_webview2_profiles(root: Path, max_age_seconds: float = 3600.0) -> None:
    now = time.time()
    try:
        for entry in root.iterdir():
            if not entry.is_dir():
                continue
            try:
                if now - entry.stat().st_mtime > max_age_seconds:
                    shutil.rmtree(entry, ignore_errors=True)
            except OSError:
                continue
    except OSError:
        pass


class _WindowEvents:
    def __init__(self) -> None:
        self.closed = threading.Event()


def _apply_dwm_dark_titlebar(hwnd: int, dark: bool) -> None:
    if not hwnd:
        return
    try:
        value = ctypes.c_int(1 if dark else 0)
        dwmapi = ctypes.windll.dwmapi
        for attr in (20, 19):
            dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd),
                ctypes.c_uint(attr),
                ctypes.byref(value),
                ctypes.sizeof(value),
            )
    except Exception:
        pass


def install_main_window_navigation_guard(main_window, expected_origin: tuple[str, str, int | None] | None) -> None:
    """Prevent the main Windows Edge WebView2 window from navigating to external sites."""
    if main_window is None or expected_origin is None:
        return
    attached = threading.Event()

    def _get_origin(raw_url: str | None) -> tuple[str, str, int | None] | None:
        parsed = urlsplit(str(raw_url or ''))
        if parsed.scheme != 'http' or parsed.hostname not in ('localhost', '127.0.0.1', '::1'):
            return None
        return parsed.scheme, parsed.hostname, parsed.port

    def _attach() -> None:
        if attached.is_set():
            return
        native_form = getattr(main_window, 'native', None)
        if native_form is None:
            return
        try:
            import clr  # noqa: F401
            from System import Action
        except Exception:
            return

        def _hook_on_ui_thread() -> None:
            if attached.is_set():
                return
            browser = getattr(native_form, 'browser', None)
            wv = getattr(browser, 'webview', None)
            if wv is None:
                return
            core = getattr(wv, 'CoreWebView2', None)

            def _bind(core_wv) -> None:
                if core_wv is None or attached.is_set():
                    return
                attached.set()

                def _on_nav_starting(_sender, args) -> None:
                    try:
                        uri = str(args.Uri or '')
                    except Exception:
                        return
                    if not uri.startswith(('http://', 'https://')):
                        return
                    if _get_origin(uri) != expected_origin:
                        args.Cancel = True
                        try:
                            webbrowser.open(uri)
                        except Exception:
                            pass

                core_wv.NavigationStarting += _on_nav_starting

            if core is not None:
                _bind(core)
            else:
                def _on_init(_sender, init_args) -> None:
                    if getattr(init_args, 'IsSuccess', False):
                        _bind(getattr(wv, 'CoreWebView2', None))

                wv.CoreWebView2InitializationCompleted += _on_init

        try:
            if getattr(native_form, 'InvokeRequired', False):
                native_form.Invoke(Action(_hook_on_ui_thread))
            else:
                _hook_on_ui_thread()
        except Exception as exc:
            logger.debug('Could not install main WebView2 navigation guard: %s', exc)

    try:
        main_window.events.shown += _attach
        main_window.events.loaded += _attach
    except Exception:
        pass


class WindowsWebView2VerificationWindow:
    """Standalone WinForms + WebView2 verification window with an isolated UserDataFolder."""

    def __init__(
        self,
        url: str,
        host_form,
        *,
        cookies: list[dict] | None = None,
        auto_close: bool = True,
        requires_auth: bool = False,
        auth_cookies: list[str] | tuple[str, ...] | None = None,
        initial_dark: bool = True,
        icon_path: str | None = None,
    ) -> None:
        self.url = url
        self.events = _WindowEvents()
        self._host_form = host_form
        self._initial_cookies = list(cookies or [])
        self._auto_close = bool(auto_close)
        self._requires_auth = bool(requires_auth)
        self._auth_cookies = frozenset(str(c).strip() for c in (auth_cookies or ()) if str(c).strip())
        self._initial_dark = bool(initial_dark)
        self._icon_path = icon_path
        self._lock = threading.Lock()
        self._latest_cookies: list[dict] = []
        self._user_agent = ''
        self._ready_event = threading.Event()
        self._form = None
        self._webview = None
        self._sync_scheduler = None
        self._culture_en_us = None
        self._auto_close_timer = None
        self._closing_with_snapshot = False
        self._saw_challenge = False
        self._browser_pid: int | None = None
        self._initial_cookie_keys = {
            (str(c.get('domain') or '').lower(), str(c.get('path') or '/'), str(c.get('name') or ''))
            for c in self._initial_cookies
            if c.get('name')
        }
        self._initial_cookie_values = _cookie_value_map(self._initial_cookies)

        profiles_root = settings.CACHE_DIR / 'webview2_verify'
        profiles_root.mkdir(parents=True, exist_ok=True)
        _cleanup_stale_webview2_profiles(profiles_root)
        self._profile_dir = profiles_root / uuid.uuid4().hex[:12]
        self._profile_dir.mkdir(parents=True, exist_ok=True)

        self._create_on_ui_thread()

    def _invoke_ui(self, fn) -> bool:
        target = self._form or self._host_form
        if target is None:
            return False
        try:
            if getattr(target, 'IsDisposed', False):
                return False
            from System import Action

            if getattr(target, 'InvokeRequired', False):
                target.Invoke(Action(fn))
            else:
                fn()
            return True
        except Exception as exc:
            logger.debug('WinForms UI invoke skipped: %s', exc)
            return False

    def _create_on_ui_thread(self) -> None:
        created = threading.Event()
        failure: list[BaseException] = []

        def _build() -> None:
            try:
                import clr  # noqa: F401
                import System.Windows.Forms as WinForms
                from System import Action, Convert, Uri
                from System.Collections.Generic import List
                from System.Drawing import Color, ColorTranslator, ContentAlignment, Font, FontStyle, Icon, Size
                from System.Globalization import CultureInfo
                from System.Threading.Tasks import Task, TaskScheduler
                from Microsoft.Web.WebView2.Core import CoreWebView2Cookie
                from Microsoft.Web.WebView2.WinForms import CoreWebView2CreationProperties, WebView2

                self._culture_en_us = CultureInfo.GetCultureInfo('en-US')
                self._sync_scheduler = TaskScheduler.FromCurrentSynchronizationContext()
                target_host = urlsplit(self.url).hostname or 'Verification'

                form = WinForms.Form()
                form.Text = f'AnimeLab — Vérification ({target_host})'
                form.Size = Size(960, 760)
                form.MinimumSize = Size(640, 480)
                form.StartPosition = WinForms.FormStartPosition.CenterScreen
                bg_hex = '#0f172a' if self._initial_dark else '#f8fafc'
                bar_hex = '#132226' if self._initial_dark else '#eef2f6'
                btn_hex = '#1e3338' if self._initial_dark else '#e2e8f0'
                fg_hex = '#f1f5f9' if self._initial_dark else '#0f172a'
                muted_hex = '#94a3b8' if self._initial_dark else '#475569'
                form.BackColor = ColorTranslator.FromHtml(bg_hex)
                if self._icon_path and os.path.isfile(self._icon_path):
                    try:
                        form.Icon = Icon(self._icon_path)
                    except Exception:
                        pass

                toolbar = WinForms.Panel()
                toolbar.Dock = WinForms.DockStyle.Top
                toolbar.Height = 46
                toolbar.Padding = WinForms.Padding(8, 7, 8, 7)
                toolbar.BackColor = ColorTranslator.FromHtml(bar_hex)

                def _make_nav_btn(text: str) -> WinForms.Button:
                    btn = WinForms.Button()
                    btn.Text = text
                    btn.Dock = WinForms.DockStyle.Left
                    btn.Width = 36
                    btn.FlatStyle = WinForms.FlatStyle.Flat
                    btn.FlatAppearance.BorderSize = 0
                    btn.BackColor = ColorTranslator.FromHtml(btn_hex)
                    btn.ForeColor = ColorTranslator.FromHtml(fg_hex)
                    btn.Font = Font('Segoe UI', 10.0, FontStyle.Bold)
                    btn.Margin = WinForms.Padding(0, 0, 4, 0)
                    return btn

                back_btn = _make_nav_btn('←')
                forward_btn = _make_nav_btn('→')
                reload_btn = _make_nav_btn('↻')
                back_btn.Enabled = False
                forward_btn.Enabled = False

                done_btn = WinForms.Button()
                done_btn.Text = 'Terminer'
                done_btn.Dock = WinForms.DockStyle.Right
                done_btn.Width = 104
                done_btn.FlatStyle = WinForms.FlatStyle.Flat
                done_btn.FlatAppearance.BorderSize = 0
                done_btn.BackColor = ColorTranslator.FromHtml('#0d9488')
                done_btn.ForeColor = Color.White
                done_btn.Font = Font('Segoe UI', 9.5, FontStyle.Bold)

                url_label = WinForms.Label()
                url_label.Text = f'{target_host}  —  {self.url}'
                url_label.Dock = WinForms.DockStyle.Fill
                url_label.TextAlign = ContentAlignment.MiddleLeft
                url_label.AutoEllipsis = True
                url_label.Padding = WinForms.Padding(10, 0, 10, 0)
                url_label.ForeColor = ColorTranslator.FromHtml(muted_hex)
                url_label.Font = Font('Segoe UI', 9.0)

                # WinForms dock order is reverse of Controls order; add Fill first then bring to front.
                toolbar.Controls.Add(url_label)
                toolbar.Controls.Add(reload_btn)
                toolbar.Controls.Add(forward_btn)
                toolbar.Controls.Add(back_btn)
                toolbar.Controls.Add(done_btn)
                url_label.BringToFront()

                wv = WebView2()
                props = CoreWebView2CreationProperties()
                props.UserDataFolder = str(self._profile_dir)
                props.AdditionalBrowserArguments = '--disable-features=ElasticOverscroll'
                wv.CreationProperties = props
                wv.Dock = WinForms.DockStyle.Fill
                wv.DefaultBackgroundColor = ColorTranslator.FromHtml(bg_hex)

                form.Controls.Add(wv)
                form.Controls.Add(toolbar)
                wv.BringToFront()

                self._form = form
                self._webview = wv

                def _update_nav() -> None:
                    try:
                        core = wv.CoreWebView2
                        if core is None:
                            return
                        back_btn.Enabled = bool(core.CanGoBack)
                        forward_btn.Enabled = bool(core.CanGoForward)
                        cur_uri = str(core.Source or self.url)
                        cur_title = ' '.join(str(core.DocumentTitle or target_host).split())[:72] or target_host
                        url_label.Text = f'{cur_title}  —  {cur_uri}'
                    except Exception:
                        pass

                def _snapshot_cookies_async(on_done=None, check_auto_close: bool = False) -> None:
                    try:
                        core = wv.CoreWebView2
                        if core is None:
                            if on_done:
                                on_done()
                            return
                        default_domain = urlsplit(str(core.Source or self.url)).hostname or target_host

                        def _on_got(task) -> None:
                            try:
                                result_list = list(task.Result)
                                serialized = []
                                for item in result_list:
                                    rec = serialize_webview2_cookie(
                                        item,
                                        default_domain=default_domain,
                                        culture_en_us=self._culture_en_us,
                                    )
                                    if rec:
                                        serialized.append(rec)
                                with self._lock:
                                    self._latest_cookies = serialized
                                if check_auto_close:
                                    _maybe_schedule_auto_close(serialized)
                            except Exception as exc:
                                logger.debug('WebView2 cookie snapshot error: %s', exc)
                            finally:
                                if on_done:
                                    on_done()

                        core.CookieManager.GetCookiesAsync('').ContinueWith(
                            Action[Task[List[CoreWebView2Cookie]]](_on_got),
                            self._sync_scheduler,
                        )
                    except Exception:
                        if on_done:
                            on_done()

                def _cancel_auto_close() -> None:
                    if self._auto_close_timer is not None:
                        try:
                            self._auto_close_timer.Stop()
                            self._auto_close_timer.Dispose()
                        except Exception:
                            pass
                        self._auto_close_timer = None

                def _close_after_snapshot() -> None:
                    if self._closing_with_snapshot or form.IsDisposed:
                        return
                    self._closing_with_snapshot = True
                    _cancel_auto_close()

                    def _do_close() -> None:
                        try:
                            if not form.IsDisposed:
                                form.Close()
                        except Exception:
                            pass

                    _snapshot_cookies_async(on_done=_do_close)

                def _maybe_schedule_auto_close(cookies_now: list[dict]) -> None:
                    if not self._auto_close or self._closing_with_snapshot or form.IsDisposed:
                        return
                    core = wv.CoreWebView2
                    if core is None:
                        return
                    cur_uri = str(core.Source or '')
                    cur_title = str(core.DocumentTitle or '')
                    should_close, self._saw_challenge = evaluate_auto_close(
                        self.url,
                        cur_uri,
                        cur_title,
                        self._initial_cookie_values,
                        cookies_now,
                        self._saw_challenge,
                        requires_auth=self._requires_auth,
                        auth_cookies=self._auth_cookies,
                    )
                    if not should_close:
                        _cancel_auto_close()
                        return
                    if self._auto_close_timer is not None:
                        return
                    timer = WinForms.Timer()
                    timer.Interval = 1500

                    def _on_tick(_s, _e) -> None:
                        _cancel_auto_close()
                        try:
                            if form.IsDisposed or wv.CoreWebView2 is None:
                                return
                            latest_uri = str(wv.CoreWebView2.Source or '')
                            latest_title = str(wv.CoreWebView2.DocumentTitle or '')
                            still_ok, self._saw_challenge = evaluate_auto_close(
                                self.url,
                                latest_uri,
                                latest_title,
                                self._initial_cookie_values,
                                self.get_cookie_records(),
                                self._saw_challenge,
                                requires_auth=self._requires_auth,
                                auth_cookies=self._auth_cookies,
                            )
                            if still_ok:
                                _close_after_snapshot()
                        except Exception:
                            pass

                    timer.Tick += _on_tick
                    self._auto_close_timer = timer
                    timer.Start()

                def _apply_cookies(records: list[dict]) -> None:
                    core = wv.CoreWebView2
                    if core is None:
                        return
                    mgr = core.CookieManager
                    for item in records:
                        name = str(item.get('name') or '')
                        if not name:
                            continue
                        value = str(item.get('value') or '')
                        domain = str(item.get('domain') or target_host)
                        path = str(item.get('path') or '/')
                        try:
                            cookie = mgr.CreateCookie(name, value, domain, path)
                            cookie.IsSecure = bool(item.get('secure', True))
                            cookie.IsHttpOnly = bool(item.get('httpOnly', False))
                            expires = item.get('expires')
                            if expires is not None and float(expires) <= time.time():
                                mgr.DeleteCookie(cookie)
                            else:
                                mgr.AddOrUpdateCookie(cookie)
                        except Exception:
                            continue

                self._snapshot_fn = _snapshot_cookies_async
                self._apply_cookies_fn = _apply_cookies
                self._close_fn = _close_after_snapshot

                back_btn.Click += lambda _s, _e: wv.CoreWebView2.GoBack() if (wv.CoreWebView2 and wv.CoreWebView2.CanGoBack) else None
                forward_btn.Click += lambda _s, _e: wv.CoreWebView2.GoForward() if (wv.CoreWebView2 and wv.CoreWebView2.CanGoForward) else None
                reload_btn.Click += lambda _s, _e: wv.CoreWebView2.Reload() if wv.CoreWebView2 else None
                done_btn.Click += lambda _s, _e: _close_after_snapshot()

                def _on_webview_ready(_sender, args) -> None:
                    if not getattr(args, 'IsSuccess', False):
                        logger.error('Verification WebView2 init failed: %s', getattr(args, 'InitializationException', ''))
                        self._ready_event.set()
                        return
                    core = wv.CoreWebView2
                    try:
                        self._browser_pid = int(Convert.ToInt32(core.BrowserProcessId))
                    except Exception:
                        self._browser_pid = None
                    try:
                        core.Settings.AreDevToolsEnabled = False
                        core.Settings.AreDefaultContextMenusEnabled = True
                        core.Settings.IsScriptEnabled = True
                        core.Settings.IsZoomControlEnabled = True
                        core.Settings.IsStatusBarEnabled = False
                    except Exception:
                        pass

                    def _on_new_window(_s, nw_args) -> None:
                        nw_args.Handled = True
                        popup_uri = str(nw_args.Uri or '')
                        if is_allowed_verification_url(popup_uri):
                            try:
                                core.Navigate(popup_uri)
                            except Exception:
                                pass

                    def _on_nav_completed(_s, _e) -> None:
                        _update_nav()
                        _snapshot_cookies_async(check_auto_close=True)

                    def _on_title_changed(_s, _e) -> None:
                        _update_nav()
                        _snapshot_cookies_async(check_auto_close=True)

                    core.NewWindowRequested += _on_new_window
                    wv.NavigationCompleted += _on_nav_completed
                    core.DocumentTitleChanged += _on_title_changed

                    # Seed initial cookies BEFORE navigating so the first request carries the session.
                    if self._initial_cookies:
                        _apply_cookies(self._initial_cookies)

                    try:
                        from System import String
                        import json

                        def _on_ua(task) -> None:
                            try:
                                raw = json.loads(str(task.Result))
                                if isinstance(raw, str) and raw.strip():
                                    self._user_agent = raw.strip()
                            except Exception:
                                pass
                            finally:
                                self._ready_event.set()

                        core.ExecuteScriptAsync('navigator.userAgent').ContinueWith(
                            Action[Task[String]](_on_ua),
                            self._sync_scheduler,
                        )
                    except Exception:
                        self._ready_event.set()

                    wv.Source = Uri(self.url)

                def _on_form_closing(_sender, args) -> None:
                    if not self._closing_with_snapshot and wv.CoreWebView2 is not None:
                        args.Cancel = True
                        _close_after_snapshot()

                def _on_form_closed(_sender, _args) -> None:
                    _cancel_auto_close()
                    self.events.closed.set()
                    self._ready_event.set()
                    profile_dir = self._profile_dir
                    browser_pid = self._browser_pid
                    try:
                        wv.Dispose()
                    except Exception:
                        pass

                    def _cleanup_dir() -> None:
                        if browser_pid:
                            try:
                                from System.Diagnostics import Process
                                proc = Process.GetProcessById(browser_pid)
                                proc.WaitForExit(3000)
                            except Exception:
                                time.sleep(0.5)
                        else:
                            time.sleep(0.5)
                        shutil.rmtree(profile_dir, ignore_errors=True)

                    threading.Thread(target=_cleanup_dir, daemon=True).start()

                wv.CoreWebView2InitializationCompleted += _on_webview_ready
                form.FormClosing += _on_form_closing
                form.FormClosed += _on_form_closed

                hwnd = int(form.Handle.ToInt64()) if hasattr(form.Handle, 'ToInt64') else int(form.Handle)
                _apply_dwm_dark_titlebar(hwnd, self._initial_dark)
                form.Show()
                form.Activate()
                wv.EnsureCoreWebView2Async(None)
            except BaseException as exc:
                failure.append(exc)
                self.events.closed.set()
                self._ready_event.set()
            finally:
                created.set()

        if not self._invoke_ui(_build):
            self.events.closed.set()
            self._ready_event.set()
            raise RuntimeError('La fenêtre principale Windows n’est pas disponible pour ouvrir la WebView.')
        created.wait(timeout=10.0)
        if failure:
            raise failure[0]

    def wait_ready(self, timeout: float = 6.0) -> str:
        self._ready_event.wait(timeout)
        return self._user_agent

    def is_closed(self) -> bool:
        return self.events.closed.is_set()

    def get_cookie_records(self, timeout: float = 4.0) -> list[dict]:
        if self.is_closed():
            with self._lock:
                return list(self._latest_cookies)
        done = threading.Event()
        ok = self._invoke_ui(lambda: self._snapshot_fn(on_done=done.set))
        if ok:
            done.wait(timeout)
        with self._lock:
            return list(self._latest_cookies)

    def set_cookies(self, cookies: list[dict]) -> None:
        if self.is_closed():
            return
        records = list(cookies or [])
        if records:
            self._invoke_ui(lambda: self._apply_cookies_fn(records))

    def destroy(self) -> None:
        if not self.is_closed():
            self._invoke_ui(lambda: self._close_fn())
            self.events.closed.wait(timeout=4.0)
        self.events.closed.set()


class WindowsWebView2VerificationOpener:
    """Callable webview_opener creating isolated Windows Edge WebView2 verification windows."""

    def __init__(self, main_window, *, icon_path: str | None = None, dark_fn=None) -> None:
        self._main_window = main_window
        self._icon_path = icon_path
        self._dark_fn = dark_fn
        self._seeds: dict[str, list[dict]] = {}
        self._cached_ua: str | None = None

    def seed_cookies(self, url: str, cookies: list[dict]) -> None:
        self._seeds[url] = list(cookies or [])

    def user_agent(self) -> str:
        if self._cached_ua:
            return self._cached_ua
        try:
            ua = self._main_window.evaluate_js('navigator.userAgent')
            if isinstance(ua, str) and ua.strip():
                self._cached_ua = ua.strip()
                return self._cached_ua
        except Exception:
            pass
        from animelab.services.network.http import source_http

        return source_http.default_user_agent

    def __call__(
        self,
        url: str,
        *,
        auto_close: bool = True,
        requires_auth: bool = False,
        auth_cookies: list[str] | tuple[str, ...] | None = None,
    ) -> WindowsWebView2VerificationWindow:
        host_form = getattr(self._main_window, 'native', None)
        if host_form is None:
            raise RuntimeError('La fenêtre native Windows n’est pas encore prête.')
        cookies = self._seeds.pop(url, [])
        initial_dark = bool(self._dark_fn()) if callable(self._dark_fn) else True
        win = WindowsWebView2VerificationWindow(
            url,
            host_form,
            cookies=cookies,
            auto_close=auto_close,
            requires_auth=requires_auth,
            auth_cookies=auth_cookies,
            initial_dark=initial_dark,
            icon_path=self._icon_path,
        )
        ua = win.wait_ready(timeout=6.0)
        if ua:
            self._cached_ua = ua
        return win
