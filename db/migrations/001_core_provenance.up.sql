-- Migration 001 UP: Core provenance tables (sources, book_pages, toc_entries, schema_migrations)
PRAGMA foreign_keys = ON;

CREATE TABLE sources (
    book_code TEXT PRIMARY KEY,
    part TEXT NOT NULL,
    title TEXT NOT NULL,
    short_title TEXT NOT NULL,
    edition TEXT NOT NULL,
    edition_label TEXT NOT NULL,
    filename TEXT NOT NULL UNIQUE,
    notes TEXT,
    page_count INTEGER NOT NULL,
    page_offset INTEGER NOT NULL,
    text_coverage_pct REAL NOT NULL,
    divider_master_page INTEGER NOT NULL UNIQUE,
    content_start_master_page INTEGER NOT NULL UNIQUE,
    end_master_page INTEGER NOT NULL UNIQUE,
    is_core INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (book_code GLOB 'B[0-9][0-9]'),
    CHECK (edition IN ('2e', '1e', '1e_revised')),
    CHECK (page_count > 0),
    CHECK (page_offset >= 0),
    CHECK (text_coverage_pct >= 0.0 AND text_coverage_pct <= 100.0),
    CHECK (divider_master_page >= 1),
    CHECK (content_start_master_page > divider_master_page),
    CHECK (end_master_page >= content_start_master_page),
    CHECK (is_core IN (0, 1))
);

CREATE TABLE book_pages (
    master_page INTEGER PRIMARY KEY,
    master_ref TEXT NOT NULL UNIQUE,
    book_code TEXT NOT NULL,
    src_pdf_page INTEGER,
    printed_page INTEGER,
    is_divider INTEGER NOT NULL DEFAULT 0,
    char_count INTEGER NOT NULL DEFAULT 0,
    raw_text TEXT NOT NULL DEFAULT '',
    megaverse_leak_flag INTEGER NOT NULL DEFAULT 0,
    megaverse_leak_terms TEXT,
    FOREIGN KEY (book_code) REFERENCES sources(book_code) ON DELETE RESTRICT,
    UNIQUE (book_code, src_pdf_page),
    CHECK (master_page >= 1),
    CHECK (master_ref GLOB 'M-[0-9][0-9][0-9][0-9]'),
    CHECK (is_divider IN (0, 1)),
    CHECK ((is_divider = 1 AND src_pdf_page IS NULL) OR (is_divider = 0 AND src_pdf_page >= 1)),
    CHECK (printed_page IS NULL OR printed_page >= 1),
    CHECK (char_count >= 0),
    CHECK (megaverse_leak_flag IN (0, 1))
);

CREATE TABLE toc_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book_code TEXT NOT NULL,
    master_page INTEGER NOT NULL,
    title TEXT NOT NULL,
    level INTEGER NOT NULL,
    src_pdf_page INTEGER NOT NULL,
    printed_page INTEGER,
    sort_order INTEGER NOT NULL,
    FOREIGN KEY (book_code) REFERENCES sources(book_code) ON DELETE CASCADE,
    FOREIGN KEY (master_page) REFERENCES book_pages(master_page) ON DELETE CASCADE,
    UNIQUE (book_code, sort_order),
    CHECK (level BETWEEN 1 AND 4),
    CHECK (src_pdf_page >= 1),
    CHECK (printed_page IS NULL OR printed_page >= 1),
    CHECK (sort_order >= 0)
);

CREATE TABLE schema_migrations (
    version TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_sources_edition_divider ON sources (edition, divider_master_page);
CREATE INDEX idx_book_pages_book_printed_mp ON book_pages (book_code, printed_page, master_page);
CREATE INDEX idx_book_pages_leak_book_mp ON book_pages (megaverse_leak_flag, book_code, master_page);
CREATE INDEX idx_toc_entries_book_level_sort ON toc_entries (book_code, level, sort_order);
CREATE INDEX idx_toc_entries_master_page ON toc_entries (master_page);

INSERT INTO schema_migrations (version, description)
VALUES ('001', 'Core provenance tables: sources, book_pages, toc_entries, schema_migrations');
