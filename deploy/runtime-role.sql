-- Run as the database owner after migrations. Set the role password with \password.
SELECT 'CREATE ROLE grove_runtime LOGIN'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'grove_runtime')
\gexec

GRANT CONNECT ON DATABASE knowledge TO grove_runtime;
GRANT USAGE ON SCHEMA public TO grove_runtime;
GRANT SELECT ON schema_migrations, settings, roles TO grove_runtime;
GRANT SELECT, INSERT, UPDATE ON users TO grove_runtime;
GRANT SELECT, INSERT, DELETE ON user_roles TO grove_runtime;
GRANT SELECT, INSERT, UPDATE, DELETE ON auth_sessions, documents, document_permissions,
    drive_accounts, chat_history, chat_rate_limits TO grove_runtime;
GRANT SELECT, INSERT, DELETE ON document_chunks, drive_states TO grove_runtime;
GRANT SELECT, INSERT ON audit_logs TO grove_runtime;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO grove_runtime;

ALTER ROLE grove_runtime IN DATABASE knowledge SET statement_timeout = '20s';
ALTER ROLE grove_runtime IN DATABASE knowledge SET lock_timeout = '6s';
ALTER ROLE grove_runtime IN DATABASE knowledge SET idle_in_transaction_session_timeout = '60s';
