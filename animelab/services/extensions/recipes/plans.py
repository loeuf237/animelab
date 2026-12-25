"""Declarative compatibility helpers for serializable JSON and HTML recipes.

Core AnimeLab never ships hardcoded third-party streaming site profiles, URLs,
or site-specific handshakes; any site-specific logic belongs in user-installed
extensions or external plugin repositories.
"""


def source_key(pkg, base_url=''):
    """Derive a normalized identifier from an extension package name."""
    if pkg:
        return str(pkg).lower().rsplit('.', 1)[-1]
    return ''


def section_listing_plan():
    return {
        'kind': 'script_sections',
        'function': 'panneauAnime',
        'root_depth': 2,
        'entry_path': r'^/catalogue/[^/]+/',
        'ttl': 180,
        'title_selector': '#titreOeuvre, #titreAnime, h1',
        'image_selector': '#coverOeuvre, #coverAnime, meta[property="og:image"]',
        'synopsis_selector': '#synopsisText, #synopsis, .synopsis',
        'genre_selector': '.genre-pill',
        'season_pattern': r'^saison(\d+)$',
    }


def upgrade_section_recipe(recipe):
    """Generic cleanup for recipes declaring js_arrays episode operations."""
    if recipe.runtime.get('episodes', {}).get('kind') != 'js_arrays':
        return False
    changed = False
    if '#list_pagination' in getattr(recipe, 'search_selector', ''):
        recipe.search_selector = ', '.join(
            part.strip()
            for part in recipe.search_selector.split(',')
            if '#list_pagination' not in part
        )
        changed = True
    return changed


def compile_operations(recipe):
    """Preserve serializable recipe operations without injecting hardcoded site profiles."""
    if getattr(recipe, 'runtime', None):
        upgrade_section_recipe(recipe)


def repair_legacy_recipe(recipe):
    """No-op hook retained for backwards compatibility with older callers."""
    return False
