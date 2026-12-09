from pathlib import Path

from psycopg.types.json import Jsonb

from .embeddings import MODEL, MODEL_REVISION
from .ingestion import prepare_document, save_chunks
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


def seed_demo(conn, settings, admin_id):
    from .sample_data import ACCOUNTS, DOCUMENTS

    for email, role in ACCOUNTS.items():
        if not conn.execute("SELECT 1 FROM users WHERE email = %s", (email,)).fetchone():
            create_user(conn, email, settings.demo_password, ["Employee", role])
    for key, title, roles, content in DOCUMENTS:
        if conn.execute("SELECT 1 FROM documents WHERE source = 'demo' AND external_id = %s", (key,)).fetchone():
            continue
        rows = prepare_document(settings.embedding_mode, content.encode(), title)
        doc = conn.execute(
            """INSERT INTO documents (title, owner_id, source, external_id)
               VALUES (%s, %s, 'demo', %s) RETURNING id""", (title, admin_id, key),
        ).fetchone()
        conn.execute(
            "INSERT INTO document_permissions SELECT %s, unnest(%s::text[]), true",
            (doc["id"], roles),
        )
        save_chunks(conn, doc["id"], rows)


def initialize(conn, settings):
    lock_policy(conn, shared=False)
    conn.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
    embedding_id = f"{MODEL}@{MODEL_REVISION}" if settings.embedding_mode == "semantic" else "demo-lexical-v1"
    conn.execute(
        "INSERT INTO settings VALUES ('embedding_id', %s) ON CONFLICT DO NOTHING", (embedding_id,),
    )
    if conn.execute("SELECT value FROM settings WHERE key = 'embedding_id'").fetchone()["value"] != embedding_id:
        raise ValueError("The database uses a different embedding model. Rebuild the index in a new database.")
    init = conn.execute("SELECT value FROM settings WHERE key = 'bootstrap_admin'").fetchone()
    if init:
        admin_id = int(init["value"])
    else:
        admin_id = create_user(conn, settings.bootstrap_email, settings.bootstrap_password, ["Admin"])
        conn.execute("INSERT INTO settings VALUES ('bootstrap_admin', %s)", (str(admin_id),))
    if settings.demo_password and not conn.execute("SELECT 1 FROM settings WHERE key = 'demo_seeded'").fetchone():
        seed_demo(conn, settings, admin_id)
        conn.execute("INSERT INTO settings VALUES ('demo_seeded', 'yes')")
