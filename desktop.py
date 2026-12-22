"""Desktop launcher and offline checks for the packaged Python + Vue app."""
import argparse
import gc
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from animelab.core.environment import getenv, update_environment
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import ProxyHandler, build_opener
import webbrowser
from animelab import __version__

# Windowed PyInstaller executables have no console streams on Windows.
for _stream in ("stdin", "stdout", "stderr"):
    if _stream == 'stdin' and '--account-worker' in sys.argv:
        continue  # The windowed worker recovers its inherited lifetime pipe.
    if getattr(sys, _stream) is None:
        setattr(sys, _stream, open(os.devnull, "r" if _stream == "stdin" else "w", encoding="utf-8"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("animelab.desktop")
if getenv("ANIMAN_LOG_FILE"):
    logging.getLogger().addHandler(logging.FileHandler(getenv("ANIMAN_LOG_FILE"), encoding="utf-8"))


_DLL_DIR_HANDLES = []


def configure_bundled_tools():
    if getattr(sys, "frozen", False):
        meipass = Path(sys._MEIPASS)
        extra_paths = [str(meipass / "bin")]
        if sys.platform == "win32":
            dll_dirs = [meipass, *sorted(p for p in meipass.glob("*.libs") if p.is_dir())]
            for candidate in dll_dirs:
                extra_paths.append(str(candidate))
                if hasattr(os, "add_dll_directory"):
                    try:
                        _DLL_DIR_HANDLES.append(os.add_dll_directory(str(candidate)))
                    except OSError:
                        pass
        os.environ["PATH"] = os.pathsep.join(extra_paths) + os.pathsep + os.environ.get("PATH", "")


def find_available_port(default_port=8080):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(("127.0.0.1", default_port))
        except OSError:
            sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_for_server(port, max_retries=80, delay=.25, shared=False):
    opener = build_opener(ProxyHandler({}))
    for _ in range(max_retries):
        try:
            path = '/healthz' if shared else '/openapi.json'
            with opener.open(f"http://127.0.0.1:{port}{path}", timeout=.5) as response:
                payload = json.load(response)
                valid = (payload.get('mode') == 'shared' and payload.get('version') == __version__) if shared else payload['info']['version'] == __version__
                if valid:
                    return True
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(delay)
    return False


def start_server(port):
    shared_options = os.getenv('ANIMELAB_DESKTOP_AUTH')
    if shared_options:
        from animelab.shared.gateway import SharedConfig, create_app
        values = json.loads(shared_options)
        app = create_app(SharedConfig(Path(values['root']), f'http://127.0.0.1:{port}',
            values['maxEngines'], values['sessionHours'], values['idleMinutes']))
        return start_asgi_server(app, port, shared=True)
    update_environment(ANIMAN_PORT=str(port), ANIMAN_HOST="127.0.0.1", ANIMAN_RELOAD="false",
                      ANIMAN_ALLOWED_HOSTS='127.0.0.1,localhost')
    from animelab.core.config import settings
    settings.PORT, settings.HOST = port, "127.0.0.1"
    settings.ALLOWED_HOSTS = ['127.0.0.1', 'localhost']
    from run import app
    if getenv('ANIMAN_DESKTOP_PREFERENCES'):
        from contextlib import asynccontextmanager
        from animelab.desktop.options import apply_download_preferences
        original_lifespan = app.router.lifespan_context
        @asynccontextmanager
        async def desktop_lifespan(application):
            async with original_lifespan(application):
                apply_download_preferences()
                yield
        app.router.lifespan_context = desktop_lifespan
    return start_asgi_server(app, port)


def start_asgi_server(app, port, shared=False):
    import uvicorn
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port,
        log_level="warning", log_config=None, access_log=False, proxy_headers=False,
        timeout_graceful_shutdown=10))
    worker = threading.Thread(target=server.run, daemon=True, name="AnimeLabServer")
    worker.start()
    if not wait_for_server(port, shared=shared) or not worker.is_alive() or not server.started:
        server.should_exit = True
        worker.join(timeout=15)
        raise RuntimeError("AnimeLab server did not become ready")
    return server, worker


def self_test():
    with tempfile.TemporaryDirectory(prefix="animan-package-check-") as directory:
        update_environment(ANIMAN_DB_PATH=str(Path(directory) / "test.sqlite3"),
            ANIMAN_CACHE_DIR=str(Path(directory) / "cache"), ANIMAN_DOWNLOAD_DIR=directory,
            ANIMAN_STARTUP_REFRESH="false")
        server, worker = start_server(find_available_port(0))
        try:
            from run import frontend_dist
            index = frontend_dist / "index.html"
            if not index.is_file() or not (frontend_dist / "assets").is_dir():
                raise RuntimeError("Packaged Vue frontend is missing")
            import re
            opener = build_opener(ProxyHandler({}))
            base = f"http://127.0.0.1:{server.config.port}"
            with opener.open(base + "/spa/", timeout=5) as response:
                html = response.read().decode()
            assets = re.findall(r'(?:src|href)="(/assets/[^" ]+)"', html)
            if not assets: raise RuntimeError("Vue asset URLs are missing")
            for asset in assets:
                with opener.open(base + asset, timeout=5) as response:
                    if not response.read(): raise RuntimeError("Empty frontend asset")
            from curl_cffi.requests import Session
            with Session(impersonate="chrome", trust_env=False) as client:
                response = client.get(base + "/openapi.json", timeout=5)
                response.raise_for_status()
                assert response.json()["info"]["version"] == __version__
            import webview
            from PySide6.QtCore import QLibraryInfo
            if not Path(QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath)).is_dir():
                raise RuntimeError('Bundled Qt platform plugins are missing')
            from animelab.services.extractors import extractor_registry
            import yt_dlp
            target = Path(directory) / "probe.mp4"
            for tool in ("ffmpeg", "ffprobe"):
                if not shutil.which(tool): raise RuntimeError(f"Missing bundled media tool: {tool}")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                "color=c=black:s=32x32:d=1", "-c:v", "mpeg4", str(target)],
                stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=30)
            probe = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(target)],
                                   stdin=subprocess.DEVNULL, check=True, capture_output=True, text=True, timeout=30)
            assert any(stream["codec_type"] == "video" for stream in json.loads(probe.stdout)["streams"])
            from animelab.services.media.integrity import verification_service
            result = verification_service.verify_file(str(target))
            if not result.valid: raise RuntimeError(f"Packaged media integrity check failed: {result.error}")
            print(json.dumps({"version":__version__, "frontend":True, "http":True,
                              "curl_cffi":True, "media_tools":True, "gui_hardware_tested":False}))
        finally:
            server.should_exit = True
            worker.join(timeout=20)
            if worker.is_alive(): raise RuntimeError("Packaged server failed to stop")
            from animelab.db.database import engine
            engine.dispose()
            gc.collect()  # Release SQLite handles before Windows removes temporary storage.


def authentication_self_test():
    """Run the delivered gateway and its real account child in disposable storage."""
    import secrets
    import httpx
    from animelab.shared.accounts import Accounts
    from animelab.core.diagnostics import remember_secret, redact_text
    previous = os.environ.get('ANIMELAB_DESKTOP_AUTH')
    with tempfile.TemporaryDirectory(prefix='animelab-auth-check-') as temporary:
        root = Path(temporary)
        password = secrets.token_urlsafe(32)
        remember_secret(password)
        Accounts(root).bootstrap('package-check', password)
        os.environ['ANIMELAB_DESKTOP_AUTH'] = json.dumps({
            'root': str(root), 'sessionHours': 2, 'idleMinutes': 10, 'maxEngines': 1})
        server = worker = None
        processes = []
        try:
            port = find_available_port(0)
            server, worker = start_server(port)
            base = f'http://127.0.0.1:{port}'
            with httpx.Client(base_url=base, trust_env=False, timeout=70) as client:
                assert client.get('/api/favorites').status_code == 401
                login = client.post('/api/auth/login', headers={'Origin': base},
                    json={'username': 'package-check', 'password': password})
                login.raise_for_status()
                assert client.get('/api/auth/me').json()['user']['admin'] is True
                assert client.get('/api/favorites').json() == []
                for path in ('/app/', '/auth/account', '/auth/client.js', '/auth/style.css'):
                    client.get(path).raise_for_status()
                processes = [item.process for item in server.config.app.state.workers.running.values()]
                assert len(processes) == 1
        except Exception:
            for logfile in root.glob('users/*/engine.log'):
                logger.error('Private engine check failed: %s', redact_text(logfile.read_text(errors='replace')[-12000:]))
            raise
        finally:
            if server:
                server.should_exit = True
                worker.join(timeout=60)
                if worker.is_alive():
                    raise RuntimeError('Authentication gateway failed to stop')
            if previous is None:
                os.environ.pop('ANIMELAB_DESKTOP_AUTH', None)
            else:
                os.environ['ANIMELAB_DESKTOP_AUTH'] = previous
        assert all(process.poll() == 0 for process in processes)
        assert not list(root.glob('users/*/ready.json'))
        print(json.dumps({'authentication': True, 'private_account_engine': True, 'graceful_shutdown': True}))


def configure_file_logging(path):
    from animelab.core.diagnostics import install_logging
    install_logging()
    logging.getLogger().addHandler(RotatingFileHandler(path, maxBytes=2_000_000, backupCount=2, encoding='utf-8'))


def engine_worker(args, directory):
    """An owned child. A native crash can never take the administration console down."""
    configure_file_logging(directory / 'engine.log')
    # WinForms can raise on its GUI thread, outside main()'s try/except.
    def thread_failure(arguments):
        logger.error('Uncaught desktop engine thread error',
                     exc_info=(arguments.exc_type, arguments.exc_value, arguments.exc_traceback))
    threading.excepthook = thread_failure
    if args.control_url:
        from animelab.core.diagnostics import remember_secret
        remember_secret(args.control_url.partition('#')[2])
    workdir = Path(args.worker)
    from animelab.desktop.lifetime import acquire_engine_lock, parent_watch
    done, monitor = parent_watch(args.control_url, workdir)
    lock = None
    try:
        lock = acquire_engine_lock(directory, workdir)
        run_engine(args, workdir)
    finally:
        done.set()
        monitor.join(timeout=4)
        if lock:
            lock.release()


def run_engine(args, workdir):
    server, worker = start_server(args.port)
    (workdir / 'ready').touch()
    try:
        if args.headless:
            while worker.is_alive() and not (workdir / 'stop').exists():
                time.sleep(.2)
        else:
            from animelab.desktop.window import open_window
            from animelab.desktop.state import load_config, state_directory
            from animelab.desktop.options import ui_path
            open_window(f'http://127.0.0.1:{args.port}' + ui_path(load_config(state_directory())), args.control_url, workdir)
    finally:
        # Lifespan shutdown pauses/persists transfers on the server event loop.
        server.should_exit = True
        worker.join(timeout=60 if os.getenv('ANIMELAB_DESKTOP_AUTH') else 20)
        if worker.is_alive():
            raise RuntimeError('Engine did not shut down in time')
        if not os.getenv('ANIMELAB_DESKTOP_AUTH'):
            from animelab.db.database import engine
            engine.dispose()


def _stop_running_instance_for_update(directory, remote_call_fn, running_record_fn):
    # Give the outgoing engine a moment to flush the HTTP response before shutting it down.
    time.sleep(.4)
    record = running_record_fn(directory)
    if not record:
        return
    try:
        remote_call_fn(record, '/api/action', {'action': 'stop'}, timeout=5)
    except (OSError, ValueError):
        return
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        try:
            remote_call_fn(record, timeout=2)
        except (OSError, ValueError):
            return
        time.sleep(.2)


def main():
    parser = argparse.ArgumentParser(description="AnimeLab desktop")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--self-test", action="store_true", help="Offline packaged backend/frontend/media checks")
    parser.add_argument('--auth-self-test', action='store_true', help='Check account authentication and private subprocesses in temporary storage')
    parser.add_argument("--headless", action="store_true", help="Run without opening a window")
    parser.add_argument('--admin', '--launcher', dest='admin', action='store_true', help='Open the native tabbed desktop launcher')
    parser.add_argument('--launch', action='store_true', help='Start the engine directly with saved settings')
    parser.add_argument('--web-admin', action='store_true', help='Open the recovery administration page in a browser')
    parser.add_argument('--browser', action='store_true', help='Use the installed browser instead of a native window')
    parser.add_argument('--port', type=int, help='Local server port (1-65535); saved for future launches')
    commands = parser.add_mutually_exclusive_group()
    commands.add_argument('--stop', action='store_true', help='Stop the active desktop instance gracefully')
    commands.add_argument('--status', action='store_true', help='Report the active desktop instance status')
    commands.add_argument('--diagnose', action='store_true', help='Export quick desktop diagnostics as JSON')
    parser.add_argument('--report-file', type=Path, help='Destination JSON for --status or --diagnose')
    parser.add_argument('--gui-self-test', action='store_true', help='Create, render and close a real native window')
    parser.add_argument('--launcher-self-test', action='store_true', help='Render every native launcher tab and close')
    parser.add_argument('--worker', help=argparse.SUPPRESS)
    parser.add_argument('--account-worker', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--control-url', help=argparse.SUPPRESS)
    parser.add_argument('--replace-instance', action='store_true', help=argparse.SUPPRESS)
    from animelab.core.browser_settings import add_browser_arguments, apply_browser_arguments
    add_browser_arguments(parser)
    args = parser.parse_args()
    apply_browser_arguments(args)
    configure_bundled_tools()
    if args.account_worker:
        from animelab.shared.worker import main as account_worker
        account_worker()
        return
    if args.auth_self_test:
        authentication_self_test()
        return
    if args.self_test:
        self_test()
        return
    if args.gui_self_test:
        from animelab.desktop.window import open_window
        with tempfile.TemporaryDirectory(prefix='animelab-gui-check-') as temporary:
            open_window(workdir=Path(temporary), probe=True)
        return
    if args.launcher_self_test:
        from animelab.desktop.launcher import open_launcher
        with tempfile.TemporaryDirectory(prefix='animelab-launcher-check-') as temporary:
            directory = Path(temporary) / 'desktop'
            directory.mkdir()
            update_environment(ANIMAN_DB_PATH=str(Path(temporary) / 'library.sqlite3'),
                              ANIMAN_CACHE_DIR=str(Path(temporary) / 'cache'),
                              ANIMAN_DOWNLOAD_DIR=str(Path(temporary) / 'downloads'))
            open_launcher(directory, probe=True)
        return
    from animelab.desktop.state import InstanceLock, load_config, state_directory, valid_port, write_json
    from animelab.desktop.control import remote_call, running_record
    from animelab.desktop.supervisor import Supervisor
    directory = state_directory()
    if args.chromium_path is not None or args.chromium_headless is not None:
        from animelab.desktop.options import preferences, normalize_config
        config = load_config(directory)
        options = preferences(config)
        if args.chromium_path is not None: options['chromiumPath'] = args.chromium_path
        if args.chromium_headless is not None: options['chromiumHeadless'] = args.chromium_headless
        write_json(directory / 'config.json', normalize_config({**config, 'launcher': options}))
    if args.worker:
        if args.port is None:
            parser.error('A worker requires --port')
        valid_port(args.port)
        engine_worker(args, directory)
        return
    configure_file_logging(directory / 'desktop.log')
    record = running_record(directory)
    if args.stop or args.status or args.diagnose:
        if args.stop:
            remote_call(record, '/api/action', {'action': 'stop'})
            deadline = time.monotonic() + 85
            while time.monotonic() < deadline:
                try:
                    remote_call(record)
                except (OSError, ValueError):
                    return
                time.sleep(.2)
            raise RuntimeError('AnimeLab did not finish shutting down within 45 seconds')
        if args.diagnose:
            try:
                result = remote_call(record, '/api/diagnostics')
            except (OSError, ValueError):
                supervisor = Supervisor(directory, load_config(directory), headless=True)
                try:
                    result = supervisor.diagnose()
                finally:
                    supervisor.control.close()
            write_json(args.report_file or directory / 'diagnostics.json', result)
        else:
            result = remote_call(record)
            if args.report_file:
                write_json(args.report_file, result)
        print(json.dumps(result, indent=2))
        return
    if args.admin or not (args.launch or args.headless or args.browser or args.web_admin):
        if args.port is not None:
            from animelab.desktop.launcher_model import LauncherModel
            model = LauncherModel(directory)
            try:
                config = model.config()
            except ValueError:
                config = {'port': valid_port(args.port), 'browser': True}
            model.save({**config, 'port': valid_port(args.port)})
        try:
            from animelab.desktop.launcher import open_launcher
            open_launcher(directory)
            return
        except Exception:
            logger.exception('Native launcher unavailable; opening browser administration')
            args.web_admin = True
    if args.replace_instance:
        _stop_running_instance_for_update(directory, remote_call, running_record)
    lock = InstanceLock(directory)
    acquired = lock.acquire()
    if not acquired and args.replace_instance:
        lock_deadline = time.monotonic() + 20
        while time.monotonic() < lock_deadline and not acquired:
            time.sleep(.15)
            acquired = lock.acquire()
    if not acquired:
        # Wait briefly if another launcher is still creating its control plane.
        for _ in range(50):
            try:
                record = running_record(directory)
                status = remote_call(record)
                if args.chromium_path is not None or args.chromium_headless is not None:
                    remote_call(record, '/api/launcher-config', load_config(directory))
                    logger.info('Verification browser settings saved; restart the running engine to apply them')
                if args.port is not None or args.browser:
                    remote_call(record, '/api/config', {
                        'port': valid_port(args.port) if args.port is not None else status['configuredPort'],
                        'browser': args.browser or status['browser'],
                    })
                if not args.headless:
                    target = f"http://127.0.0.1:{record['port']}/#{record['token']}"
                    webbrowser.open(target if args.web_admin or not status['ready'] else status['url'])
                return
            except (OSError, ValueError):
                time.sleep(.1)
        raise RuntimeError('Another desktop instance owns the lock but is not responding')
    try:
        try:
            config = load_config(directory)
        except ValueError:
            if args.port is None:
                raise
            config = {'port': valid_port(args.port), 'browser': False}
        if args.port is not None:
            config['port'] = valid_port(args.port)
            write_json(directory / 'config.json', config)
        elif getenv('ANIMAN_PORT'):
            config['port'] = valid_port(int(getenv('ANIMAN_PORT')))
        if args.browser:
            config['browser'] = True
        Supervisor(directory, config, headless=args.headless, admin=args.web_admin).run()
    finally:
        lock.release()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        logger.exception("AnimeLab failed to start or complete its package checks")
        if sys.platform == 'win32' and not any(flag in sys.argv for flag in ('--worker', '--self-test', '--gui-self-test', '--launcher-self-test')):
            import ctypes
            ctypes.windll.user32.MessageBoxW(None,
                'AnimeLab could not start. Check ~/.animan/desktop/desktop.log in your user folder.\n'
                'Open Administration from the extracted application folder, or use --admin --port 8080.',
                'AnimeLab — Startup error', 0x10)
        raise SystemExit(1)
