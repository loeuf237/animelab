"""Ordered, transactional SQLite upgrades. No destructive downgrade on user data."""
from dataclasses import dataclass
from collections.abc import Callable, Sequence
from sqlalchemy.engine import Connection, Engine


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    apply: Callable[[Connection], None]


def bootstrap(conn):
    import animelab.models
    animelab.models.register_all()
    from animelab.db.database import Base
    Base.metadata.create_all(bind=conn)


def download_identity(conn):
    # Vérifier colonnes existantes de download_tasks
    result = conn.exec_driver_sql("PRAGMA table_info(download_tasks)").fetchall()
    existing_cols = {row[1] for row in result}
    new_cols = [
        ("verificationUrl", "VARCHAR"),
        ("animeUrl", "VARCHAR DEFAULT ''"),
        ("version", "VARCHAR DEFAULT ''"),
        ("verificationStatus", "VARCHAR DEFAULT 'UNVERIFIED'"),
        ("videoDuration", "FLOAT"),
        ("verifiedAt", "DATETIME"),
        ("verificationError", "VARCHAR"),
        ("selectedServer", "VARCHAR"),
        ("selectedQuality", "VARCHAR"),
        ("exportStatus", "VARCHAR NOT NULL DEFAULT 'NOT_REQUESTED'"),
        ("exportUrisJson", "VARCHAR NOT NULL DEFAULT '[]'"),
        ("exportDestination", "VARCHAR"),
        ("exportError", "VARCHAR"),
        ("exportAttempts", "INTEGER NOT NULL DEFAULT 0"),
        ("exportedAt", "DATETIME"),
    ]
    for col_name, col_type in new_cols:
        if col_name not in existing_cols:
            conn.exec_driver_sql(f"ALTER TABLE download_tasks ADD COLUMN {col_name} {col_type}")


def tracking_and_exports(conn):
    existing_favorites = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(favorites)")}
    for name, declaration in [
        ("autoDownloadVersion", "VARCHAR DEFAULT ''"),
        ("autoDownloadSubtitles", "BOOLEAN DEFAULT 0"),
        ("autoDownloadServer", "VARCHAR"),
        ("autoDownloadQuality", "VARCHAR"),
        ("autoDownloadInitialized", "BOOLEAN DEFAULT 0"),
        ("autoDownloadError", "VARCHAR"),
    ]:
        if name not in existing_favorites:
            conn.exec_driver_sql(f'ALTER TABLE favorites ADD COLUMN "{name}" {declaration}')
    # Older Android builds stored export failure in the transfer error.
    # Do not infer EXPORTED for old completed tasks without URI evidence.
    conn.exec_driver_sql("""
        UPDATE download_tasks SET exportStatus='EXPORT_FAILED', exportError=error,
            exportAttempts=MAX(exportAttempts, 1), error=NULL
        WHERE status='COMPLETED' AND error LIKE 'Android export failed;%'
    """)


def configuration_tables(conn):
    conn.exec_driver_sql("""
        CREATE TABLE IF NOT EXISTS network_proxy_settings (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            enabled INTEGER NOT NULL DEFAULT 0,
            proxy_type TEXT NOT NULL DEFAULT 'http',
            host TEXT NOT NULL DEFAULT '',
            port INTEGER DEFAULT NULL,
            username TEXT DEFAULT '',
            password TEXT DEFAULT '',
            custom_url TEXT DEFAULT '',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    conn.exec_driver_sql("""
        CREATE TABLE IF NOT EXISTS source_settings (
            source_id TEXT PRIMARY KEY,
            settings_json TEXT NOT NULL,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    conn.exec_driver_sql("""
        CREATE TABLE IF NOT EXISTS extension_repos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    conn.exec_driver_sql("""
        CREATE TABLE IF NOT EXISTS imported_extensions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            repo_id INTEGER NOT NULL,
            pkg TEXT NOT NULL,
            name TEXT NOT NULL,
            lang TEXT NOT NULL,
            version TEXT,
            apk_url TEXT,
            base_url TEXT,
            icon_url TEXT,
            sources_meta TEXT,
            is_enabled INTEGER DEFAULT 0,
            recipe_json TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (repo_id) REFERENCES extension_repos(id) ON DELETE CASCADE,
            UNIQUE(repo_id, pkg)
        );
    """)
    conn.exec_driver_sql("""
        CREATE TABLE IF NOT EXISTS public_proxy_pool (id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL)
    """)



def playback_tracking(conn):
    from animelab.models.playback import PlaybackProgress
    PlaybackProgress.__table__.create(bind=conn,checkfirst=True)


def extension_observability(conn):
    columns={row[1] for row in conn.exec_driver_sql('PRAGMA table_info(imported_extensions)')}
    if 'recipe_revision' not in columns:
        conn.exec_driver_sql('ALTER TABLE imported_extensions ADD COLUMN recipe_revision INTEGER NOT NULL DEFAULT 0')
    conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS extension_recipe_versions ('
        'id INTEGER PRIMARY KEY, ext_id INTEGER NOT NULL REFERENCES imported_extensions(id) ON DELETE CASCADE, '
        'revision INTEGER NOT NULL, schema_version INTEGER NOT NULL, fingerprint TEXT NOT NULL, '
        'recipe_json TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(ext_id,revision))')
    conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS extension_health ('
        'ext_id INTEGER NOT NULL REFERENCES imported_extensions(id) ON DELETE CASCADE, operation TEXT NOT NULL, '
        'status TEXT NOT NULL, code TEXT NOT NULL, checked_at TEXT NOT NULL, success_at TEXT, '
        'failure_streak INTEGER NOT NULL DEFAULT 0, duration_ms FLOAT NOT NULL DEFAULT 0, result_count INTEGER NOT NULL DEFAULT 0, '
        'recipe_revision INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(ext_id,operation))')


def download_preferences(conn):
    conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS download_preferences ('
        'id INTEGER PRIMARY KEY CHECK(id=1), '
        'max_concurrent INTEGER NOT NULL CHECK(max_concurrent>=1), '
        'global_limit INTEGER NOT NULL CHECK(global_limit>=0), '
        'plex_org INTEGER NOT NULL CHECK(plex_org IN (0,1)), '
        'user_agent TEXT NOT NULL, default_server TEXT NOT NULL)')


def extension_update_management(conn):
    columns = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info(imported_extensions)')}
    new_cols = [
        ('installed_version', 'TEXT'),
        ('available_version', 'TEXT'),
        ('available_apk_url', 'TEXT'),
        ('has_update', 'INTEGER NOT NULL DEFAULT 0'),
        ('updated_at', 'TEXT'),
    ]
    for col_name, col_type in new_cols:
        if col_name not in columns:
            conn.exec_driver_sql(f'ALTER TABLE imported_extensions ADD COLUMN {col_name} {col_type}')
    conn.exec_driver_sql("""
        UPDATE imported_extensions
        SET available_version = COALESCE(available_version, version),
            available_apk_url = COALESCE(available_apk_url, apk_url),
            installed_version = CASE
                WHEN installed_version IS NOT NULL THEN installed_version
                WHEN is_enabled = 1 OR (recipe_json IS NOT NULL AND recipe_json != '') THEN version
                ELSE NULL
            END
    """)


def extension_update_source_url(conn):
    # Separate migration: installations may already have applied version 8.
    columns = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info(imported_extensions)')}
    if 'available_base_url' not in columns:
        conn.exec_driver_sql('ALTER TABLE imported_extensions ADD COLUMN available_base_url TEXT')


def media_profiles(conn):
    columns = {row[1] for row in conn.exec_driver_sql('PRAGMA table_info(download_tasks)')}
    for name, default in (('mediaJson', '{}'), ('outputProfileJson', '')):
        if name not in columns:
            conn.exec_driver_sql(f"ALTER TABLE download_tasks ADD COLUMN {name} TEXT NOT NULL DEFAULT '{default}'")
    # Keep legacy JSON/status/files intact; snapshots are derived on load and
    # written on the next normal save, never by rewriting completed downloads.
    conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS media_track ('
        'task_id TEXT NOT NULL REFERENCES download_tasks(id) ON DELETE CASCADE, '
        'track_id TEXT NOT NULL, kind TEXT NOT NULL, metadata_json TEXT NOT NULL, '
        'PRIMARY KEY(task_id,track_id))')
    conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS task_track_selection ('
        'task_id TEXT NOT NULL REFERENCES download_tasks(id) ON DELETE CASCADE, '
        'track_id TEXT NOT NULL, selection_json TEXT NOT NULL, PRIMARY KEY(task_id,track_id))')
    conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS subtitle_asset ('
        'id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES download_tasks(id) ON DELETE CASCADE, '
        'track_id TEXT NOT NULL, path TEXT NOT NULL, fingerprint TEXT, provider TEXT)')
    conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS transfer_attempt ('
        'id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES download_tasks(id) ON DELETE CASCADE, '
        'backend TEXT NOT NULL, version TEXT NOT NULL, representation TEXT NOT NULL, '
        'status TEXT NOT NULL, checkpoint_json TEXT NOT NULL DEFAULT \'{}\')')
    conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS output_artifact ('
        'id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES download_tasks(id) ON DELETE CASCADE, '
        'path TEXT NOT NULL, profile_json TEXT NOT NULL, verified INTEGER NOT NULL DEFAULT 0)')


def subtitle_provider_secrets(conn):
    conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS subtitle_provider_secret ('
                         'provider TEXT PRIMARY KEY, payload TEXT NOT NULL)')


def extension_lifecycle(conn):
    additions = {
        'extension_repos': [('signing_key', 'TEXT'), ('pending_signing_key', 'TEXT'),
                            ('metadata_json', "TEXT NOT NULL DEFAULT '{}'"), ('last_error', 'TEXT'),
                            ('checked_at', 'TEXT'), ('snapshot_hash', 'TEXT')],
        'imported_extensions': [('installed_code', 'INTEGER'), ('available_code', 'INTEGER'),
                                ('extension_lib', 'TEXT'), ('declared_signer', 'TEXT'),
                                ('catalog_state', "TEXT NOT NULL DEFAULT 'available'"),
                                ('runtime', "TEXT NOT NULL DEFAULT 'recipe'"), ('artifact_sha256', 'TEXT')],
    }
    for table, columns in additions.items():
        known = {row[1] for row in conn.exec_driver_sql(f'PRAGMA table_info({table})')}
        for name, definition in columns:
            if name not in known:
                conn.exec_driver_sql(f'ALTER TABLE {table} ADD COLUMN {name} {definition}')
    conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS extension_offers ('
        'repo_id INTEGER NOT NULL REFERENCES extension_repos(id), pkg TEXT NOT NULL, '
        'version_code INTEGER, version_name TEXT NOT NULL, extension_lib TEXT, signer TEXT, '
        'apk_url TEXT NOT NULL, metadata_json TEXT NOT NULL, present INTEGER NOT NULL DEFAULT 1, '
        'PRIMARY KEY(repo_id,pkg))')
    conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS extension_artifacts ('
        'sha256 TEXT PRIMARY KEY, pkg TEXT NOT NULL, version_code INTEGER, api TEXT, '
        'signer TEXT, path TEXT NOT NULL, authentication TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)')
    conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS extension_sources ('
        'source_key TEXT PRIMARY KEY, ext_id INTEGER REFERENCES imported_extensions(id), '
        'upstream_id TEXT, pkg TEXT NOT NULL, name TEXT NOT NULL, lang TEXT NOT NULL, base_url TEXT NOT NULL, '
        'runtime TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 0, hidden INTEGER NOT NULL DEFAULT 0, '
        'pinned INTEGER NOT NULL DEFAULT 0, metadata_json TEXT NOT NULL DEFAULT \'{}\', '
        'preferences_json TEXT NOT NULL DEFAULT \'{}\')')
    conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS extension_operations ('
        'id TEXT PRIMARY KEY, ext_id INTEGER REFERENCES imported_extensions(id), action TEXT NOT NULL, '
        'state TEXT NOT NULL, progress INTEGER NOT NULL DEFAULT 0, error TEXT, '
        'created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)')
    conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS extension_trust ('
        'pkg TEXT NOT NULL, version_code INTEGER NOT NULL, signer TEXT NOT NULL, '
        'created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(pkg,version_code,signer))')
    conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS extension_source_aliases ('
        'alias TEXT PRIMARY KEY, source_key TEXT NOT NULL REFERENCES extension_sources(source_key))')


def native_extension_references(conn):
    conn.exec_driver_sql('CREATE TABLE extension_native_references ('
        'source_key TEXT NOT NULL, kind TEXT NOT NULL, public_url TEXT NOT NULL, native_url TEXT NOT NULL, '
        'metadata_json TEXT NOT NULL, metadata_size INTEGER NOT NULL, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, '
        "CHECK(kind IN ('anime','episode')), PRIMARY KEY(source_key,kind,public_url))")
    conn.exec_driver_sql('CREATE TABLE extension_reference_budget ('
        'id INTEGER PRIMARY KEY CHECK(id=1), used_bytes INTEGER NOT NULL DEFAULT 0, used_rows INTEGER NOT NULL DEFAULT 0)')
    conn.exec_driver_sql('INSERT INTO extension_reference_budget(id) VALUES (1)')


def startup_preferences(conn):
    conn.exec_driver_sql('CREATE TABLE app_preferences (key TEXT PRIMARY KEY, value TEXT NOT NULL)')


def seanime_extensions(conn):
    conn.exec_driver_sql("""
        CREATE TABLE IF NOT EXISTS seanime_repos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            kind TEXT NOT NULL DEFAULT 'marketplace',
            is_active INTEGER NOT NULL DEFAULT 1,
            last_error TEXT,
            checked_at TEXT,
            snapshot_hash TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.exec_driver_sql("""
        CREATE TABLE IF NOT EXISTS seanime_extensions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            repo_id INTEGER NOT NULL REFERENCES seanime_repos(id) ON DELETE CASCADE,
            ext_id TEXT NOT NULL,
            name TEXT NOT NULL,
            version TEXT NOT NULL DEFAULT '1.0.0',
            installed_version TEXT,
            available_version TEXT,
            has_update INTEGER NOT NULL DEFAULT 0,
            ext_type TEXT NOT NULL,
            language TEXT NOT NULL DEFAULT 'javascript',
            lang TEXT NOT NULL DEFAULT 'en',
            author TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL DEFAULT '',
            notes TEXT NOT NULL DEFAULT '',
            icon_url TEXT NOT NULL DEFAULT '',
            website TEXT NOT NULL DEFAULT '',
            readme TEXT NOT NULL DEFAULT '',
            manifest_uri TEXT NOT NULL DEFAULT '',
            payload_uri TEXT NOT NULL DEFAULT '',
            payload TEXT NOT NULL DEFAULT '',
            payload_sha256 TEXT NOT NULL DEFAULT '',
            user_config_json TEXT NOT NULL DEFAULT '{}',
            saved_config_json TEXT NOT NULL DEFAULT '{}',
            marketplace_meta_json TEXT NOT NULL DEFAULT '{}',
            catalog_state TEXT NOT NULL DEFAULT 'available',
            is_installed INTEGER NOT NULL DEFAULT 0,
            is_enabled INTEGER NOT NULL DEFAULT 0,
            last_error TEXT,
            health_json TEXT NOT NULL DEFAULT '{}',
            installed_at TEXT,
            updated_at TEXT,
            UNIQUE(repo_id, ext_id)
        )
    """)
    conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS idx_seanime_extensions_ext_id ON seanime_extensions(ext_id)')
    conn.exec_driver_sql('CREATE INDEX IF NOT EXISTS idx_seanime_extensions_enabled ON seanime_extensions(is_enabled)')


def anime_detail_cache(conn):
    from animelab.models.anime_detail_cache import AnimeDetailSnapshot
    AnimeDetailSnapshot.__table__.create(bind=conn, checkfirst=True)


def universal_metadata_cache(conn):
    conn.exec_driver_sql("""
        CREATE TABLE IF NOT EXISTS series_metadata_links (
            series_url TEXT PRIMARY KEY,
            source TEXT NOT NULL DEFAULT '',
            raw_title TEXT NOT NULL DEFAULT '',
            canonical_key TEXT NOT NULL DEFAULT '',
            season_number INTEGER NOT NULL DEFAULT 1,
            manual_override INTEGER NOT NULL DEFAULT 0,
            disabled INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        )
    """)
    conn.exec_driver_sql("""
        CREATE TABLE IF NOT EXISTS canonical_metadata_cache (
            canonical_key TEXT NOT NULL,
            locale TEXT NOT NULL,
            matcher_version INTEGER NOT NULL DEFAULT 1,
            provider TEXT NOT NULL DEFAULT '',
            series_json TEXT NOT NULL DEFAULT '{}',
            episodes_json TEXT NOT NULL DEFAULT '{}',
            updated_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            PRIMARY KEY (canonical_key, locale)
        )
    """)
    conn.exec_driver_sql(
        'CREATE INDEX IF NOT EXISTS idx_series_metadata_links_canonical '
        'ON series_metadata_links(canonical_key)'
    )


MIGRATIONS = (
    Migration(1, 'core_tables', bootstrap),
    Migration(2, 'download_identity_and_verification', download_identity),
    Migration(3, 'tracking_and_native_export', tracking_and_exports),
    Migration(4, 'source_extension_and_network_settings', configuration_tables),
    Migration(5, 'playback_positions_and_selection', playback_tracking),
    Migration(6, 'extension_recipe_history_and_health', extension_observability),
    Migration(7, 'persistent_download_preferences', download_preferences),
    Migration(8, 'extension_update_management', extension_update_management),
    Migration(9, 'extension_update_source_url', extension_update_source_url),
    Migration(10, 'media_tracks_and_output_profiles', media_profiles),
    Migration(11, 'encrypted_subtitle_provider_credentials', subtitle_provider_secrets),
    Migration(12, 'extension_catalog_installation_and_runtime', extension_lifecycle),
    Migration(13, 'persistent_native_extension_references', native_extension_references),
    Migration(14, 'startup_appearance_and_update_preferences', startup_preferences),
    Migration(15, 'seanime_extensions', seanime_extensions),
    Migration(16, 'anime_detail_cache', anime_detail_cache),
    Migration(17, 'universal_metadata_cache', universal_metadata_cache),
)


def migrate(engine: Engine, migrations: Sequence[Migration] = MIGRATIONS) -> None:
    versions = [m.version for m in migrations]
    if versions != list(range(1, len(versions) + 1)):
        raise ValueError('Migration versions must be consecutive and start at 1')
    if 10 in versions:
        backup_before_media_upgrade(engine)
    with engine.connect() as conn:
        try:
            # Explicit BEGIN is necessary: pysqlite otherwise auto-commits DDL.
            # IMMEDIATE also serializes simultaneous first starts across processes.
            conn.exec_driver_sql('BEGIN IMMEDIATE')
            conn.exec_driver_sql('CREATE TABLE IF NOT EXISTS schema_migrations ('
                                 'version INTEGER PRIMARY KEY, name TEXT NOT NULL, '
                                 'applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)')
            applied = dict(conn.exec_driver_sql('SELECT version, name FROM schema_migrations').all())
            if list(sorted(applied)) != versions[:len(applied)]:
                raise RuntimeError('Unknown or incomplete database migration history; use a compatible AnimeLab version')
            for migration in migrations:
                if migration.version in applied:
                    if applied[migration.version] != migration.name:
                        raise RuntimeError('Database migration identity mismatch')
                    continue
                migration.apply(conn)
                conn.exec_driver_sql('INSERT INTO schema_migrations(version, name) VALUES (?, ?)',
                                     (migration.version, migration.name))
            conn.commit()
        except BaseException:
            conn.rollback()
            raise


def backup_before_media_upgrade(engine: Engine) -> None:
    """SQLite backup includes WAL; never copy a live database file with shutil."""
    from contextlib import closing
    import os
    from pathlib import Path
    import sqlite3
    import tempfile
    name = engine.url.database
    if not name or name == ':memory:' or not Path(name).is_file():
        return
    with closing(sqlite3.connect(name)) as source:
        history = source.execute("SELECT name FROM sqlite_master WHERE name='schema_migrations'").fetchone()
        if not history:
            # Bootstrap upgrades old unversioned libraries too.
            if not source.execute("SELECT name FROM sqlite_master WHERE name='download_tasks'").fetchone():
                return
        elif source.execute('SELECT COALESCE(MAX(version),0) FROM schema_migrations').fetchone()[0] >= 10:
            return
        if list(Path(name).parent.glob(Path(name).name + '.before-media-v10*.sqlite3')):
            return  # A previous, published backup must never be overwritten.
        descriptor, temporary = tempfile.mkstemp(prefix='.media-v10-backup-', dir=Path(name).parent)
        os.close(descriptor)
        try:
            with closing(sqlite3.connect(temporary)) as target:
                source.backup(target)
                if target.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                    raise RuntimeError('Media migration backup failed integrity check')
            # Publish a unique completed snapshot atomically. Concurrent startups
            # can create distinct backups; neither observes a half-written file.
            # Windows CRT _commit() rejects os.fsync() on read-only descriptors,
            # and sqlite3 connections must be closed before replace/unlink.
            import uuid
            destination = Path(name + '.before-media-v10.' + uuid.uuid4().hex + '.sqlite3')
            with open(temporary, 'r+b') as complete:
                complete.flush()
                os.fsync(complete.fileno())
            Path(temporary).replace(destination)
        finally:
            Path(temporary).unlink(missing_ok=True)
