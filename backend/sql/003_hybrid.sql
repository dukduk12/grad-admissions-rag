CREATE INDEX IF NOT EXISTS chunks_lexical_idx
    ON chunks USING gin (to_tsvector('simple', text_content));
