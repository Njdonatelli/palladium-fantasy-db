-- Migration 004 (DOWN): Restore legacy_raw_text into raw_text and remove re-OCR columns.

UPDATE book_pages
SET raw_text = legacy_raw_text,
    char_count = length(legacy_raw_text)
WHERE legacy_raw_text IS NOT NULL;

DROP INDEX IF EXISTS idx_book_pages_reocr_engine;

ALTER TABLE book_pages DROP COLUMN reocr_updated_at;
ALTER TABLE book_pages DROP COLUMN reocr_confidence;
ALTER TABLE book_pages DROP COLUMN reocr_engine;
ALTER TABLE book_pages DROP COLUMN reocr_text;
ALTER TABLE book_pages DROP COLUMN legacy_raw_text;
