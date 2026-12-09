CREATE TABLE chat_rate_limits (
    user_id bigint PRIMARY KEY REFERENCES users ON DELETE CASCADE,
    window_started_at timestamptz NOT NULL DEFAULT now(),
    requests integer NOT NULL CHECK (requests > 0)
);
