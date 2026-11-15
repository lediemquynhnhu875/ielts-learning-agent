CREATE TABLE listening_audio_job (
    item_id uuid PRIMARY KEY REFERENCES content_item(item_id) ON DELETE CASCADE,
    status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'finished', 'failed')),
    attempts integer NOT NULL DEFAULT 0,
    available_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX listening_audio_job_pending
    ON listening_audio_job (available_at, item_id) WHERE status = 'pending';
