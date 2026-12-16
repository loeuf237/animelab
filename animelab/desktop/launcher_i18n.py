"""Small native UI catalogue backed by shared `animelab/locales/{fr,en}/desktop.json`."""
import locale

from animelab.i18n import translator

TEXT = {
    'fr': translator.get_namespace('desktop', 'fr'),
    'en': translator.get_namespace('desktop', 'en'),
}


def language(value='auto'):
    if value in ('fr', 'en'):
        return value
    return 'fr' if (locale.getlocale()[0] or '').lower().startswith('fr') else 'en'
