CREATE TABLE mock_exam_set (
    set_id uuid PRIMARY KEY,
    number bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE mock_exam_component (
    set_id uuid NOT NULL REFERENCES mock_exam_set(set_id),
    skill text NOT NULL CHECK (skill IN ('listening', 'reading', 'writing', 'speaking')),
    slot smallint NOT NULL,
    item_id uuid NOT NULL UNIQUE REFERENCES content_item(item_id),
    snapshot jsonb NOT NULL CHECK (jsonb_typeof(snapshot) = 'object'),
    audio bytea,
    PRIMARY KEY (set_id, skill, slot),
    CHECK (slot BETWEEN 1 AND CASE skill
        WHEN 'listening' THEN 4 WHEN 'reading' THEN 3 WHEN 'writing' THEN 2 ELSE 1 END),
    CHECK ((skill = 'listening') = (audio IS NOT NULL)),
    CHECK (audio IS NULL OR octet_length(audio) BETWEEN 1 AND 29000000)
);
