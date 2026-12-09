CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS users (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email text UNIQUE NOT NULL,
    password_hash text NOT NULL,
    active boolean NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS roles (
    name text PRIMARY KEY
);

INSERT INTO roles VALUES ('Admin'), ('Employee'), ('Developer'), ('HR') ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS user_roles (
    user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    role text NOT NULL REFERENCES roles(name),
    PRIMARY KEY (user_id, role)
);

CREATE TABLE IF NOT EXISTS documents (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    title text NOT NULL,
    owner_id bigint REFERENCES users,
    source text NOT NULL DEFAULT 'upload' CHECK (source IN ('upload', 'demo', 'drive')),
    external_id text,
    source_version text,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source, external_id)
);

CREATE TABLE IF NOT EXISTS document_permissions (
    document_id uuid NOT NULL REFERENCES documents ON DELETE CASCADE,
    role text NOT NULL REFERENCES roles(name),
    can_read boolean NOT NULL,
    PRIMARY KEY (document_id, role)
);

CREATE TABLE IF NOT EXISTS document_chunks (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id uuid NOT NULL REFERENCES documents ON DELETE CASCADE,
    chunk_index integer NOT NULL,
    page integer,
    content text NOT NULL,
    embedding vector(384) NOT NULL,
    UNIQUE (document_id, chunk_index)
);

CREATE TABLE IF NOT EXISTS settings (
    key text PRIMARY KEY,
    value text NOT NULL
);

CREATE TABLE IF NOT EXISTS drive_accounts (
    user_id bigint PRIMARY KEY REFERENCES users ON DELETE CASCADE,
    subject text UNIQUE NOT NULL,
    email text NOT NULL,
    encrypted_token text NOT NULL,
    generation uuid NOT NULL DEFAULT gen_random_uuid()
);

CREATE TABLE IF NOT EXISTS drive_states (
    state text PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    expires_at timestamptz NOT NULL,
    verifier text NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_history (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    question text NOT NULL,
    response jsonb NOT NULL,
    context_chunk_ids bigint[] NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS chat_history_user_idx ON chat_history (user_id, id DESC);

CREATE TABLE IF NOT EXISTS audit_logs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id bigint REFERENCES users ON DELETE SET NULL,
    event_type text NOT NULL,
    detail jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);
