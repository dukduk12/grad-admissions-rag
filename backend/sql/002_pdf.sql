ALTER TABLE documents ADD COLUMN IF NOT EXISTS source_type TEXT NOT NULL DEFAULT 'html';
ALTER TABLE documents ADD COLUMN IF NOT EXISTS parent_url TEXT;
ALTER TABLE documents ADD COLUMN IF NOT EXISTS admission_round TEXT;
ALTER TABLE documents ADD COLUMN IF NOT EXISTS page_count INTEGER;
ALTER TABLE documents ADD COLUMN IF NOT EXISTS file_sha256 CHAR(64);
ALTER TABLE chunks ADD COLUMN IF NOT EXISTS page_number INTEGER;
CREATE INDEX IF NOT EXISTS documents_round_idx ON documents(source, academic_year, admission_round);
