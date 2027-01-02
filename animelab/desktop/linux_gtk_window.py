"""Self-contained GTK3 + WebKit2GTK native window host executed under system Python on Linux.

This module uses only Python standard library modules at import time and imports
``gi`` (GTK 3 / WebKit2GTK) lazily inside :func:`run_window` so virtual environments
that lack compiled PyGObject wheels can spawn the system Python interpreter.
"""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit
import webbrowser

_DARK_BG = '#0b1517'
_LIGHT_BG = '#f5fafb'


def get_local_origin(url: str | None) -> tuple[str, str, int | None] | None:
    """Return ``(scheme, hostname, port)`` only for local HTTP origins."""
    parsed = urlsplit(str(url or ''))
    if parsed.scheme != 'http' or parsed.hostname not in ('localhost', '127.0.0.1', '::1'):
        return None
    return parsed.scheme, parsed.hostname, parsed.port


def format_origin(origin: tuple[str, str, int | None] | None) -> str | None:
    """Format a validated local origin tuple as ``window.location.origin``."""
    if origin is None:
        return None
    scheme, host, port = origin
    host_part = f'[{host}]' if ':' in host else host
    if port is None or port == 80:
        return f'{scheme}://{host_part}'
    return f'{scheme}://{host_part}:{port}'


def sanitize_title(title: str | None) -> str:
    """Normalize whitespace and cap length of a native window title."""
    return ' '.join(str(title or 'AnimeLab').split())[:120] or 'AnimeLab'


def build_bridge_script(expected_origin: str) -> str:
    """Return the WebKit UserScript exposing ``window.pywebview.api`` for a trusted local origin."""
    origin_literal = json.dumps(expected_origin)
    return f"""(function () {{
  var expectedOrigin = {origin_literal};
  if (window.location.origin !== expectedOrigin) return;
  if (window.__animelabGtkBridgeInstalled) return;
  window.__animelabGtkBridgeInstalled = true;
  var nextId = 0;
  var pending = Object.create(null);

  window.__animelabBridgeResolve = function (id, ok, value) {{
    var entry = pending[id];
    if (!entry) return;
    delete pending[id];
    if (ok) entry.resolve(value);
    else entry.reject(new Error(typeof value === 'string' ? value : 'Native bridge error'));
  }};

  function invoke(method) {{
    var args = Array.prototype.slice.call(arguments, 1);
    if (window.location.origin !== expectedOrigin) {{
      return Promise.reject(new Error('Desktop native actions are available only in the local AnimeLab window'));
    }}
    var handlers = window.webkit && window.webkit.messageHandlers;
    var bridge = handlers && handlers.animelabBridge;
    if (!bridge || typeof bridge.postMessage !== 'function') {{
      return Promise.reject(new Error('AnimeLab native bridge unavailable'));
    }}
    var id = ++nextId;
    return new Promise(function (resolve, reject) {{
      pending[id] = {{ resolve: resolve, reject: reject }};
      try {{
        bridge.postMessage(JSON.stringify({{ id: id, method: method, args: args }}));
      }} catch (err) {{
        delete pending[id];
        reject(err);
      }}
    }});
  }}

  window.pywebview = {{
    api: {{
      platform_info: function () {{ return invoke('platform_info'); }},
      set_title: function (title) {{ return invoke('set_title', title); }},
      set_theme: function (theme) {{ return invoke('set_theme', theme); }},
      open_pip: function (url, title) {{ return invoke('open_pip', url, title || 'AnimeLab — PiP'); }},
      close_pip: function (payload) {{ return invoke('close_pip', payload || null); }},
      restore_pip: function (payload) {{ return invoke('restore_pip', payload || null); }},
      set_pip: function (enabled) {{ return invoke('set_pip', Boolean(enabled)); }},
      choose_download_directory: function () {{ return invoke('choose_download_directory'); }},
      choose_local_folder: function () {{ return invoke('choose_local_folder'); }},
      choose_external_player: function () {{ return invoke('choose_external_player'); }}
    }}
  }};

  function fireReady() {{
    window.dispatchEvent(new Event('pywebviewready'));
  }}
  if (document.readyState === 'loading') {{
    document.addEventListener('DOMContentLoaded', fireReady, {{ once: true }});
  }} else {{
    setTimeout(fireReady, 0);
  }}
}})();"""


def _extract_js_message(message: object) -> str:
    """Read string payload from WebKit2 JavascriptResult across WebKitGTK versions."""
    if hasattr(message, 'get_js_value'):
        val = message.get_js_value()  # type: ignore[attr-defined]
        return str(val.to_string()) if val is not None else ''
    if hasattr(message, 'to_string'):
        return str(message.to_string())  # type: ignore[attr-defined]
    if hasattr(message, 'get_value'):
        val = message.get_value()  # type: ignore[attr-defined]
        return str(val.to_string()) if val is not None else ''
    return ''


def _eval_js(webview: object, script: str, callback=None) -> None:
    """Evaluate JavaScript on a WebKit2.WebView handling 2.40+ and older APIs."""
    if hasattr(webview, 'evaluate_javascript'):
        webview.evaluate_javascript(script, -1, None, None, None, callback, None)  # type: ignore[attr-defined]
    else:
        webview.run_javascript(script, None, callback, None)  # type: ignore[attr-defined]


def _eval_js_text(webview: object, res: object) -> str | None:
    """Extract string result from evaluate_javascript / run_javascript finish."""
    if hasattr(webview, 'evaluate_javascript_finish'):
        val = webview.evaluate_javascript_finish(res)  # type: ignore[attr-defined]
        return str(val.to_string()) if val is not None else None
    result = webview.run_javascript_finish(res)  # type: ignore[attr-defined]
    if result is not None and hasattr(result, 'get_js_value'):
        val = result.get_js_value()
        return str(val.to_string()) if val is not None else None
    return None


def _open_launcher(launcher_cmd: list[str]) -> None:
    if not launcher_cmd:
        return
    subprocess.Popen(
        [*launcher_cmd, '--launcher'],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def run_window(config: dict) -> None:
    """Create and run the GTK3 + WebKit2GTK native window from JSON config."""
    import gi

    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    try:
        gi.require_version('WebKit2', '4.1')
    except ValueError:
        gi.require_version('WebKit2', '4.0')
    from gi.repository import Gdk, GLib, Gtk, WebKit2

    GLib.set_prgname('animelab')
    GLib.set_application_name('AnimeLab')

    probe = bool(config.get('probe'))
    url = config.get('url')
    workdir_raw = config.get('workdir')
    workdir = Path(workdir_raw) if workdir_raw else None
    initial_dark = bool(config.get('initial_dark', True))
    has_control = bool(config.get('has_control'))
    launcher_cmd = [str(item) for item in (config.get('launcher_cmd') or [])]
    width = int(config.get('width') or (640 if probe else 1280))
    height = int(config.get('height') or (480 if probe else 820))
    min_width = int(config.get('min_width') or (320 if probe else 800))
    min_height = int(config.get('min_height') or (240 if probe else 600))
    icon_path = config.get('icon')

    expected_origin = get_local_origin(url) if not probe else get_local_origin('http://127.0.0.1/')
    expected_origin_str = format_origin(expected_origin)

    win = Gtk.Window(title='AnimeLab — Window check' if probe else 'AnimeLab')
    win.set_default_size(width, height)
    geom = Gdk.Geometry()
    geom.min_width = min_width
    geom.min_height = min_height
    win.set_geometry_hints(None, geom, Gdk.WindowHints.MIN_SIZE)
    if icon_path and Path(icon_path).is_file():
        try:
            win.set_icon_from_file(str(icon_path))
        except Exception:
            pass

    vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    win.add(vbox)

    menubar = None
    if has_control and not probe:
        menubar = Gtk.MenuBar()
        root_item = Gtk.MenuItem(label='AnimeLab')
        submenu = Gtk.Menu()
        admin_item = Gtk.MenuItem(label='Administration')
        admin_item.connect('activate', lambda *_: _open_launcher(launcher_cmd))
        quit_item = Gtk.MenuItem(label='Quit / Quitter')
        quit_item.connect('activate', lambda *_: win.close())
        submenu.append(admin_item)
        submenu.append(quit_item)
        root_item.set_submenu(submenu)
        menubar.append(root_item)
        vbox.pack_start(menubar, False, False, 0)

    pip_state: dict[str, object] = {'window': None, 'webview': None, 'closing': False, 'synced': False}

    def _dispatch_pip_sync_to_main(payload_obj: object) -> None:
        if probe:
            return
        try:
            if isinstance(payload_obj, str) and payload_obj.strip():
                parsed = json.loads(payload_obj)
            elif isinstance(payload_obj, dict):
                parsed = payload_obj
            else:
                parsed = {'action': 'closed'}
        except Exception:
            parsed = {'action': 'closed'}
        script = (
            "window.dispatchEvent(new CustomEvent('animelab:desktop-pip-sync', "
            f"{{ detail: {json.dumps(parsed)} }}));"
        )
        try:
            _eval_js(wv, script)
        except Exception:
            pass

    def close_pip_window(payload_obj: object = None, *, restore_main: bool = False, notify_main: bool = True) -> bool:
        pip_win = pip_state.get('window')
        was_open = pip_win is not None
        if notify_main and not pip_state.get('synced') and (was_open or payload_obj is not None):
            pip_state['synced'] = True
            _dispatch_pip_sync_to_main(payload_obj if payload_obj is not None else {'action': 'closed'})
        if restore_main:
            try:
                win.present()
            except Exception:
                pass
        if pip_win is not None and not pip_state.get('closing'):
            pip_state['closing'] = True
            pip_state['window'] = None
            pip_state['webview'] = None
            try:
                pip_win.destroy()
            except Exception:
                pass
            pip_state['closing'] = False
        return False

    def open_pip_window(target_url: str, title: str = 'AnimeLab — PiP') -> bool:
        if expected_origin is None or expected_origin_str is None:
            return False
        if get_local_origin(target_url) != expected_origin:
            raise PermissionError('PiP window may only open the local AnimeLab origin')
        clean_title = sanitize_title(title or 'AnimeLab — PiP')
        existing_win = pip_state.get('window')
        existing_wv = pip_state.get('webview')
        if existing_win is not None and existing_wv is not None:
            pip_state['synced'] = False
            try:
                existing_win.set_title(clean_title)
                existing_wv.load_uri(str(target_url))
                existing_win.present()
                return True
            except Exception:
                close_pip_window(notify_main=False)

        pip_win = Gtk.Window(title=clean_title)
        pip_w, pip_h = 480, 270
        pip_win.set_default_size(pip_w, pip_h)
        pip_geom = Gdk.Geometry()
        pip_geom.min_width = 320
        pip_geom.min_height = 180
        pip_win.set_geometry_hints(None, pip_geom, Gdk.WindowHints.MIN_SIZE)
        pip_win.set_keep_above(True)
        if icon_path and Path(icon_path).is_file():
            try:
                pip_win.set_icon_from_file(str(icon_path))
            except Exception:
                pass

        pip_ucm = WebKit2.UserContentManager()
        pip_ucm.register_script_message_handler('animelabBridge')
        pip_ucm.add_script(
            WebKit2.UserScript(
                build_bridge_script(expected_origin_str),
                WebKit2.UserContentInjectedFrames.TOP_FRAME,
                WebKit2.UserScriptInjectionTime.START,
                None,
                None,
            )
        )
        try:
            pip_wv = WebKit2.WebView(web_context=wv.get_context(), user_content_manager=pip_ucm)
        except Exception:
            pip_wv = WebKit2.WebView.new_with_user_content_manager(pip_ucm)

        pip_settings = pip_wv.get_settings()
        for prop, value in (
            ('enable_javascript', True),
            ('enable_mediasource', True),
            ('enable_media_stream', True),
            ('enable_webgl', True),
            ('enable_developer_extras', False),
        ):
            setter = f'set_{prop}'
            if hasattr(pip_settings, setter):
                try:
                    getattr(pip_settings, setter)(value)
                except Exception:
                    pass

        black_rgba = Gdk.RGBA()
        if black_rgba.parse('#000000'):
            try:
                pip_wv.set_background_color(black_rgba)
            except Exception:
                pass

        def resolve_pip_call(req_id: int, ok: bool, value: object) -> None:
            script = (
                'window.__animelabBridgeResolve && '
                f'window.__animelabBridgeResolve({json.dumps(req_id)}, {json.dumps(ok)}, {json.dumps(value)});'
            )
            _eval_js(pip_wv, script)

        def on_pip_bridge_message(_manager, message) -> None:
            raw = _extract_js_message(message)
            try:
                payload = json.loads(raw)
            except Exception:
                return
            if not isinstance(payload, dict) or 'id' not in payload:
                return
            req_id = payload['id']
            if get_local_origin(pip_wv.get_uri()) != expected_origin:
                resolve_pip_call(req_id, False, 'Origin mismatch')
                return
            method = payload.get('method')
            args = payload.get('args') if isinstance(payload.get('args'), list) else []
            try:
                if method == 'platform_info':
                    resolve_pip_call(req_id, True, {'runtime': 'desktop', 'os': 'linux', 'pipWindow': True})
                elif method == 'set_title':
                    clean = sanitize_title(args[0] if args else 'AnimeLab — PiP')
                    pip_win.set_title(clean)
                    resolve_pip_call(req_id, True, clean)
                elif method == 'restore_pip':
                    resolve_pip_call(req_id, True, True)
                    GLib.idle_add(lambda: (close_pip_window(args[0] if args else {'action': 'restore'}, restore_main=True), False)[1])
                elif method == 'close_pip':
                    resolve_pip_call(req_id, True, True)
                    GLib.idle_add(lambda: (close_pip_window(args[0] if args else {'action': 'closed'}, restore_main=False), False)[1])
                else:
                    resolve_pip_call(req_id, False, f'Unsupported PiP action: {method}')
            except Exception as exc:
                resolve_pip_call(req_id, False, str(exc))

        pip_ucm.connect('script-message-received::animelabBridge', on_pip_bridge_message)

        def on_pip_decide_policy(_webview, decision, decision_type):
            if decision_type != WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
                return False
            nav_action = decision.get_navigation_action() if hasattr(decision, 'get_navigation_action') else None
            req = nav_action.get_request() if nav_action is not None and hasattr(nav_action, 'get_request') else None
            uri = str(req.get_uri() or '') if req is not None else ''
            if uri.startswith(('http://', 'https://')) and get_local_origin(uri) != expected_origin:
                decision.ignore()
                return True
            return False

        pip_wv.connect('decide-policy', on_pip_decide_policy)

        def on_pip_load_changed(webview, event) -> None:
            if event == WebKit2.LoadEvent.FINISHED and get_local_origin(webview.get_uri()) == expected_origin:
                _eval_js(webview, "window.dispatchEvent(new Event('pywebviewready'))")

        pip_wv.connect('load-changed', on_pip_load_changed)

        def on_pip_destroy(*_args) -> None:
            if pip_state.get('window') is pip_win:
                pip_state['window'] = None
                pip_state['webview'] = None
            if not pip_state.get('synced') and not pip_state.get('closing'):
                pip_state['synced'] = True
                _dispatch_pip_sync_to_main({'action': 'closed'})

        pip_win.connect('destroy', on_pip_destroy)
        pip_win.add(pip_wv)

        try:
            display = Gdk.Display.get_default()
            gdk_win = win.get_window()
            monitor = (
                display.get_monitor_at_window(gdk_win)
                if display is not None and gdk_win is not None
                else (display.get_primary_monitor() if display is not None else None)
            )
            if monitor is not None:
                area = monitor.get_workarea()
                pip_win.move(
                    max(area.x, area.x + area.width - pip_w - 24),
                    max(area.y, area.y + area.height - pip_h - 24),
                )
        except Exception:
            pass

        pip_state['window'] = pip_win
        pip_state['webview'] = pip_wv
        pip_state['synced'] = False
        pip_wv.load_uri(str(target_url))
        pip_win.show_all()
        return True

    def set_pip_mode(enabled: bool) -> bool:
        # Never shrink the main application window; PiP uses a dedicated floating window.
        if not bool(enabled):
            close_pip_window(notify_main=False)
        return False

    ucm = WebKit2.UserContentManager()
    wv = WebKit2.WebView.new_with_user_content_manager(ucm)

    wv_settings = wv.get_settings()
    for prop, value in (
        ('enable_javascript', True),
        ('enable_mediasource', True),
        ('enable_media_stream', True),
        ('enable_webgl', True),
        ('enable_developer_extras', False),
    ):
        setter = f'set_{prop}'
        if hasattr(wv_settings, setter):
            try:
                getattr(wv_settings, setter)(value)
            except Exception:
                pass

    def apply_theme(dark: bool) -> None:
        gtk_settings = Gtk.Settings.get_default()
        if gtk_settings is not None:
            try:
                gtk_settings.set_property('gtk-application-prefer-dark-theme', bool(dark))
            except Exception:
                pass
        rgba = Gdk.RGBA()
        if rgba.parse(_DARK_BG if dark else _LIGHT_BG):
            try:
                wv.set_background_color(rgba)
            except Exception:
                pass

    apply_theme(initial_dark)
    vbox.pack_start(wv, True, True, 0)

    def choose_download_directory(dialog_title: str = 'AnimeLab') -> str | None:
        selected = None
        if hasattr(Gtk, 'FileChooserNative'):
            try:
                dialog = Gtk.FileChooserNative.new(
                    dialog_title,
                    win,
                    Gtk.FileChooserAction.SELECT_FOLDER,
                    '_Open',
                    '_Cancel',
                )
                if dialog.run() == Gtk.ResponseType.ACCEPT:
                    selected = dialog.get_filename()
                dialog.destroy()
                return selected
            except Exception:
                selected = None
        dialog = Gtk.FileChooserDialog(
            title=dialog_title,
            parent=win,
            action=Gtk.FileChooserAction.SELECT_FOLDER,
        )
        dialog.add_buttons(
            Gtk.STOCK_CANCEL,
            Gtk.ResponseType.CANCEL,
            Gtk.STOCK_OPEN,
            Gtk.ResponseType.ACCEPT,
        )
        try:
            if dialog.run() == Gtk.ResponseType.ACCEPT:
                selected = dialog.get_filename()
        finally:
            dialog.destroy()
        return selected

    def choose_external_player() -> str | None:
        selected = None
        if hasattr(Gtk, 'FileChooserNative'):
            try:
                dialog = Gtk.FileChooserNative.new(
                    'AnimeLab',
                    win,
                    Gtk.FileChooserAction.OPEN,
                    '_Open',
                    '_Cancel',
                )
                if dialog.run() == Gtk.ResponseType.ACCEPT:
                    selected = dialog.get_filename()
                dialog.destroy()
                return selected
            except Exception:
                selected = None
        dialog = Gtk.FileChooserDialog(
            title='AnimeLab',
            parent=win,
            action=Gtk.FileChooserAction.OPEN,
        )
        dialog.add_buttons(
            Gtk.STOCK_CANCEL,
            Gtk.ResponseType.CANCEL,
            Gtk.STOCK_OPEN,
            Gtk.ResponseType.ACCEPT,
        )
        try:
            if dialog.run() == Gtk.ResponseType.ACCEPT:
                selected = dialog.get_filename()
        finally:
            dialog.destroy()
        return selected

    def resolve_bridge_call(req_id: int, ok: bool, value: object) -> None:
        script = (
            'window.__animelabBridgeResolve && '
            f'window.__animelabBridgeResolve({json.dumps(req_id)}, {json.dumps(ok)}, {json.dumps(value)});'
        )
        _eval_js(wv, script)

    if not probe and expected_origin_str is not None:
        ucm.register_script_message_handler('animelabBridge')
        user_script = WebKit2.UserScript(
            build_bridge_script(expected_origin_str),
            WebKit2.UserContentInjectedFrames.TOP_FRAME,
            WebKit2.UserScriptInjectionTime.START,
            None,
            None,
        )
        ucm.add_script(user_script)

        def on_bridge_message(_manager, message) -> None:
            raw = _extract_js_message(message)
            try:
                payload = json.loads(raw)
            except Exception:
                return
            if not isinstance(payload, dict) or 'id' not in payload:
                return
            req_id = payload['id']
            if expected_origin is None or get_local_origin(wv.get_uri()) != expected_origin:
                resolve_bridge_call(
                    req_id,
                    False,
                    'Desktop native actions are available only in the local AnimeLab window',
                )
                return
            method = payload.get('method')
            args = payload.get('args') if isinstance(payload.get('args'), list) else []
            try:
                if method == 'platform_info':
                    resolve_bridge_call(req_id, True, {'runtime': 'desktop', 'os': 'linux'})
                elif method == 'set_title':
                    clean = sanitize_title(args[0] if args else 'AnimeLab')
                    win.set_title(clean)
                    resolve_bridge_call(req_id, True, clean)
                elif method == 'set_theme':
                    dark = str(args[0] if args else 'dark').strip().lower() != 'light'
                    apply_theme(dark)
                    resolve_bridge_call(req_id, True, True)
                elif method == 'open_pip':
                    target_url = str(args[0]) if args else ''
                    title = str(args[1]) if len(args) > 1 else 'AnimeLab — PiP'
                    opened = open_pip_window(target_url, title)
                    resolve_bridge_call(req_id, True, opened)
                elif method == 'close_pip':
                    close_pip_window(args[0] if args else None, notify_main=False)
                    resolve_bridge_call(req_id, True, True)
                elif method == 'restore_pip':
                    close_pip_window(args[0] if args else {'action': 'restore'}, restore_main=True)
                    resolve_bridge_call(req_id, True, True)
                elif method == 'set_pip':
                    active = set_pip_mode(bool(args[0]) if args else False)
                    resolve_bridge_call(req_id, True, active)
                elif method == 'choose_download_directory':
                    resolve_bridge_call(req_id, True, choose_download_directory())
                elif method == 'choose_local_folder':
                    resolve_bridge_call(
                        req_id, True, choose_download_directory('AnimeLab — Importer un dossier local')
                    )
                elif method == 'choose_external_player':
                    resolve_bridge_call(req_id, True, choose_external_player())
                else:
                    resolve_bridge_call(req_id, False, f'Unsupported desktop action: {method}')
            except Exception as exc:
                resolve_bridge_call(req_id, False, str(exc))

        ucm.connect('script-message-received::animelabBridge', on_bridge_message)

    def on_create(_webview, navigation_action):
        req = navigation_action.get_request() if hasattr(navigation_action, 'get_request') else None
        uri = str(req.get_uri() or '') if req is not None else ''
        if uri.startswith(('http://', 'https://')):
            if expected_origin is not None and get_local_origin(uri) == expected_origin:
                wv.load_uri(uri)
            else:
                webbrowser.open(uri)
        return None

    wv.connect('create', on_create)

    if not probe and expected_origin is not None:
        def on_decide_policy(_webview, decision, decision_type):
            if decision_type != WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
                return False
            nav_action = decision.get_navigation_action() if hasattr(decision, 'get_navigation_action') else None
            req = nav_action.get_request() if nav_action is not None and hasattr(nav_action, 'get_request') else None
            uri = str(req.get_uri() or '') if req is not None else ''
            if uri.startswith(('http://', 'https://')) and get_local_origin(uri) != expected_origin:
                decision.ignore()
                webbrowser.open(uri)
                return True
            return False

        wv.connect('decide-policy', on_decide_policy)

    shown_done = False

    def mark_shown() -> None:
        nonlocal shown_done
        if shown_done:
            return
        shown_done = True
        if workdir is not None:
            (workdir / 'shown').touch()

    def quit_gtk() -> None:
        close_pip_window(notify_main=False)
        if Gtk.main_level() > 0:
            Gtk.main_quit()

    win.connect('map-event', lambda *_: (mark_shown(), False)[1])
    win.connect('destroy', lambda *_: quit_gtk())

    if workdir is not None and not probe:
        def watch_stop() -> bool:
            if (workdir / 'stop').exists():
                win.destroy()
                return False
            return True

        GLib.timeout_add(200, watch_stop)

    try:
        fd = sys.stdin.fileno()

        def on_stdin_hup(_src, _cond) -> bool:
            win.destroy()
            return False

        GLib.io_add_watch(fd, GLib.IO_HUP | GLib.IO_ERR, on_stdin_hup)
    except Exception:
        pass

    if probe:
        probe_handled = False

        def on_probe_js(webview, res, _data) -> None:
            try:
                text = _eval_js_text(webview, res)
            except Exception:
                text = None
            if text == 'AnimeLab window OK':
                if workdir is not None:
                    (workdir / 'loaded').touch()
                GLib.timeout_add(300, lambda: (win.destroy(), False)[1])

        def on_probe_load_changed(webview, event) -> None:
            nonlocal probe_handled
            if event == WebKit2.LoadEvent.FINISHED and not probe_handled:
                probe_handled = True
                _eval_js(webview, 'document.getElementById("probe").textContent', on_probe_js)

        wv.connect('load-changed', on_probe_load_changed)
        wv.load_html('<html><body><p id="probe">AnimeLab window OK</p></body></html>', 'http://127.0.0.1/')
        GLib.timeout_add_seconds(15, lambda: (win.destroy(), False)[1])
    elif url:
        def on_app_load_changed(webview, event) -> None:
            if (
                event == WebKit2.LoadEvent.FINISHED
                and expected_origin is not None
                and get_local_origin(webview.get_uri()) == expected_origin
            ):
                _eval_js(webview, "window.dispatchEvent(new Event('pywebviewready'))")

        wv.connect('load-changed', on_app_load_changed)
        wv.load_uri(str(url))

    win.show_all()
    GLib.idle_add(lambda: (mark_shown(), False)[1])
    Gtk.main()


if __name__ == '__main__':
    line = sys.stdin.readline()
    if not line.strip():
        raise SystemExit(1)
    run_window(json.loads(line))
