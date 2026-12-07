-- Migration 004 (UP): Add non-breaking dual-layer re-OCR provenance columns to book_pages.
-- Preserves original embedded PDF OCR text in legacy_raw_text while allowing
-- promoted re-OCR / clean text layers in reocr_text + raw_text.

ALTER TABLE book_pages ADD COLUMN legacy_raw_text TEXT;
ALTER TABLE book_pages ADD COLUMN reocr_text TEXT;
ALTER TABLE book_pages ADD COLUMN reocr_engine TEXT;
ALTER TABLE book_pages ADD COLUMN reocr_confidence REAL;
ALTER TABLE book_pages ADD COLUMN reocr_updated_at TEXT;

CREATE INDEX IF NOT EXISTS idx_book_pages_reocr_engine ON book_pages(reocr_engine);
