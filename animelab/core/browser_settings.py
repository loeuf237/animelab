"""Operator-controlled browser executable and optional headless verification."""
import json
import os
from pathlib import Path
import shutil
import tempfile

ALLOWED_COOKIE_BROWSERS = frozenset({
    '', 'firefox', 'chrome', 'chromium', 'brave', 'edge', 'vivaldi', 'opera',
})


def _normalize_cookie_browser(raw: object) -> str:
    if not isinstance(raw, str):
        raise ValueError('cookieSourceBrowser must be a string')
    clean = raw.strip()
    if not clean:
        return ''
    if any(c in clean for c in '\x00\r\n/\\') or len(clean) > 160:
        raise ValueError('Unsupported cookie source browser')
    browser, _, profile = clean.partition(':')
    browser_id = browser.strip().lower()
    if browser_id not in ALLOWED_COOKIE_BROWSERS or not browser_id:
        raise ValueError('Unsupported cookie source browser')
    prof = profile.strip()
    return f'{browser_id}:{prof}' if prof else browser_id


def executable(value):
    if not isinstance(value, str) or len(value) > 4096 or any(c in value for c in '\x00\r\n'):
        raise ValueError('Invalid Chromium executable path')
    value = value.strip()
    if not value:
        return ''
    path = Path(value).expanduser()
    if path.is_dir() and path.suffix == '.app':
        binaries = path / 'Contents' / 'MacOS'
        path = binaries / path.stem
    resolved = str(path.resolve()) if path.is_absolute() else shutil.which(value)
    if not resolved or not Path(resolved).is_file() or not os.access(resolved, os.X_OK):
        raise ValueError('Chromium executable not found or not executable')
    return resolved


class VerificationSettings:
    _REQUIRED_KEYS = {'chromiumPath', 'headless'}
    _OPTIONAL_KEYS = {'persistSessions', 'importBrowserCookies', 'cookieSourceBrowser'}

    def __init__(self, path=None):
        self._path = Path(path) if path is not None else None

    @property
    def path(self):
        if self._path is not None:
            return self._path
        from animelab.core.config import settings
        return settings.CACHE_DIR / 'verification-browser.json'

    def snapshot(self):
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        path = os.getenv('ANIMELAB_CHROMIUM_PATH', data.get('chromiumPath', ''))
        headless = (os.environ['ANIMELAB_CHROMIUM_HEADLESS'].lower() in ('1', 'true', 'yes')
                    if 'ANIMELAB_CHROMIUM_HEADLESS' in os.environ else data.get('headless', False))
        persist = data.get('persistSessions', True)
        import_cookies = data.get('importBrowserCookies', True)
        try:
            cookie_browser = _normalize_cookie_browser(str(data.get('cookieSourceBrowser', '') or ''))
        except ValueError:
            cookie_browser = ''
        return {
            'chromiumPath': path,
            'headless': bool(headless),
            'persistSessions': bool(persist),
            'importBrowserCookies': bool(import_cookies),
            'cookieSourceBrowser': cookie_browser,
            'managed': any(key in os.environ for key in ('ANIMELAB_CHROMIUM_PATH', 'ANIMELAB_CHROMIUM_HEADLESS')),
        }

    def save(self, data):
        if not isinstance(data, dict):
            raise ValueError('Expected chromiumPath and a boolean headless setting')
        keys = set(data)
        if not self._REQUIRED_KEYS.issubset(keys) or not keys.issubset(self._REQUIRED_KEYS | self._OPTIONAL_KEYS):
            raise ValueError('Expected chromiumPath and a boolean headless setting')
        if type(data['headless']) is not bool:
            raise ValueError('Expected chromiumPath and a boolean headless setting')
        if 'persistSessions' in data and type(data['persistSessions']) is not bool:
            raise ValueError('persistSessions must be a boolean')
        if 'importBrowserCookies' in data and type(data['importBrowserCookies']) is not bool:
            raise ValueError('importBrowserCookies must be a boolean')
        cookie_browser = ''
        if 'cookieSourceBrowser' in data:
            cookie_browser = _normalize_cookie_browser(data['cookieSourceBrowser'])
        if self.snapshot()['managed']:
            raise ValueError('Browser settings are controlled by launcher or startup environment; change them there and restart')
        current = self.snapshot()
        values = {
            'chromiumPath': executable(data['chromiumPath']),
            'headless': data['headless'],
            'persistSessions': data['persistSessions'] if 'persistSessions' in data else current['persistSessions'],
            'importBrowserCookies': (
                data['importBrowserCookies']
                if 'importBrowserCookies' in data
                else current['importBrowserCookies']
            ),
            'cookieSourceBrowser': cookie_browser if 'cookieSourceBrowser' in data else current['cookieSourceBrowser'],
        }
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, temporary = tempfile.mkstemp(dir=self.path.parent, prefix='.browser-')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as handle:
                json.dump(values, handle)
            os.replace(temporary, self.path)
        finally:
            Path(temporary).unlink(missing_ok=True)
        return self.snapshot()


verification_settings = VerificationSettings()


def add_browser_arguments(parser):
    import argparse
    parser.add_argument('--chromium-path', type=executable, default=None,
                        help='Path to an installed Chromium/Chrome/Edge/Brave executable for source verification')
    parser.add_argument('--chromium-headless', action=argparse.BooleanOptionalAction, default=None,
                        help='Run verification Chromium without a display; interactive CAPTCHAs still require a visible browser')


def apply_browser_arguments(args):
    if args.chromium_path is not None:
        os.environ['ANIMELAB_CHROMIUM_PATH'] = args.chromium_path
    if args.chromium_headless is not None:
        os.environ['ANIMELAB_CHROMIUM_HEADLESS'] = str(args.chromium_headless).lower()
