ALTER TABLE documents ADD COLUMN version integer NOT NULL DEFAULT 1;
ALTER TABLE documents ADD COLUMN updated_at timestamptz;
UPDATE documents SET updated_at = created_at;
ALTER TABLE documents ALTER COLUMN updated_at SET DEFAULT now();
ALTER TABLE documents ALTER COLUMN updated_at SET NOT NULL;

CREATE INDEX chat_history_context_idx ON chat_history USING gin (context_chunk_ids);
