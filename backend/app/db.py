from pathlib import Path

from psycopg.types.json import Jsonb

from .embeddings import MODEL, MODEL_REVISION
from .ingestion import chunk_pages, prepare_chunks, save_chunks
from .security import PASSWORDS

POLICY_LOCK = 4710581


def lock_policy(conn, *, shared=True):
    # Chat holds this lock through answer generation. Policy writers wait
    # for in-flight reads and new reads see the committed policy.
    sql = "SELECT pg_advisory_xact_lock_shared(%s)" if shared else "SELECT pg_advisory_xact_lock(%s)"
    conn.execute(sql, (POLICY_LOCK,))


def audit(conn, event_type, user_id=None, **detail):
    conn.execute(
        "INSERT INTO audit_logs (user_id, event_type, detail) VALUES (%s, %s, %s)",
        (user_id, event_type, Jsonb(detail)),
    )


def migration_files():
    root = Path(__file__).parent
    return [root / "schema.sql", *sorted((root / "migrations").glob("*.sql"))]


def migrate(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
        name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now()
    )""")
    applied = {row["name"] for row in conn.execute("SELECT name FROM schema_migrations")}
    for path in migration_files():
        if path.name not in applied:
            conn.execute(path.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO schema_migrations (name) VALUES (%s)", (path.name,))


def create_user(conn, email, password, roles):
    user = conn.execute(
        "INSERT INTO users (email, password_hash) VALUES (%s, %s) RETURNING id",
        (email, PASSWORDS.hash(password)),
    ).fetchone()
    replace_roles(conn, user["id"], roles)
    return user["id"]


def replace_roles(conn, user_id, roles):
    conn.execute("DELETE FROM user_roles WHERE user_id = %s", (user_id,))
    conn.execute(
        "INSERT INTO user_roles (user_id, role) SELECT %s, unnest(%s::text[])",
        (user_id, roles),
    )


def remove_document_history(conn, document_id):
    return conn.execute(
        """DELETE FROM chat_history WHERE context_chunk_ids && ARRAY(
            SELECT id FROM document_chunks WHERE document_id = %s
        )""",
        (document_id,),
    ).rowcount


def seed_demo(conn, settings, admin_id):
    from .sample_data import ACCOUNTS, DEMO_DATA_VERSION, DETAILS, DOCUMENTS

    for email, role in ACCOUNTS.items():
        if not conn.execute("SELECT 1 FROM users WHERE email = %s", (email,)).fetchone():
            create_user(conn, email, settings.demo_password, ["Employee", role])
    for key, title, roles, content in DOCUMENTS:
        sections = [content, *DETAILS[key]]
        original = ("\n\n".join([title.removesuffix(".txt"), *sections]) + "\n").encode()
        rows = prepare_chunks(settings.embedding_mode, chunk_pages([(None, text) for text in sections]))
        old = conn.execute(
            "SELECT id FROM documents WHERE source = 'demo' AND external_id = %s", (key,),
        ).fetchone()
        if old:
            existing = conn.execute(
                "SELECT count(*) AS total FROM document_chunks WHERE document_id = %s", (old["id"],),
            ).fetchone()["total"]
            conn.execute(
                """UPDATE documents SET original_file = %s, version = version + 1, updated_at = now()
                   WHERE id = %s""", (original, old["id"]),
            )
            if existing < len(rows):
                save_chunks(conn, old["id"], rows[existing:], start_index=existing)
            continue
        doc = conn.execute(
            """INSERT INTO documents (title, owner_id, source, external_id, original_file)
               VALUES (%s, %s, 'demo', %s, %s) RETURNING id""", (title, admin_id, key, original),
        ).fetchone()
        conn.execute(
            "INSERT INTO document_permissions SELECT %s, unnest(%s::text[]), true",
            (doc["id"], roles),
        )
        save_chunks(conn, doc["id"], rows)
    conn.execute(
        """INSERT INTO settings VALUES ('demo_seeded', %s)
           ON CONFLICT (key) DO UPDATE SET value = excluded.value""", (DEMO_DATA_VERSION,),
    )


def embedding_id(settings):
    return f"{MODEL}@{MODEL_REVISION}" if settings.embedding_mode == "semantic" else "demo-lexical-v1"


def verify_database(conn, settings):
    applied = {row["name"] for row in conn.execute("SELECT name FROM schema_migrations")}
    if applied != {path.name for path in migration_files()}:
        raise ValueError("The database schema does not match this release. Run the matching migrations first.")
    values = {row["key"]: row["value"] for row in conn.execute("SELECT key, value FROM settings")}
    if values.get("embedding_id") != embedding_id(settings):
        raise ValueError("The database uses a different embedding model. Rebuild the index in a new database.")
    if "bootstrap_admin" not in values:
        raise ValueError("The workspace has not been initialized.")
    if settings.production and "demo_seeded" in values:
        raise ValueError("Production requires a database that has never been seeded with demo accounts.")


def initialize(conn, settings):
    lock_policy(conn, shared=False)
    migrate(conn)
    conn.execute(
        "INSERT INTO settings VALUES ('embedding_id', %s) ON CONFLICT DO NOTHING", (embedding_id(settings),),
    )
    init = conn.execute("SELECT value FROM settings WHERE key = 'bootstrap_admin'").fetchone()
    if init:
        admin_id = int(init["value"])
    else:
        if not settings.bootstrap_email or not settings.bootstrap_password:
            raise ValueError("Set bootstrap credentials before starting a new database.")
        admin_id = create_user(conn, settings.bootstrap_email, settings.bootstrap_password, ["Admin"])
        conn.execute("INSERT INTO settings VALUES ('bootstrap_admin', %s)", (str(admin_id),))
    verify_database(conn, settings)
    if settings.demo_password:
        from .sample_data import DEMO_DATA_VERSION

        seeded = conn.execute("SELECT value FROM settings WHERE key = 'demo_seeded'").fetchone()
        if not seeded or seeded["value"] != DEMO_DATA_VERSION:
            seed_demo(conn, settings, admin_id)
