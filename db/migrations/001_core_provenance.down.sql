-- Migration 001 DOWN: Roll back core provenance tables
PRAGMA foreign_keys = ON;

DROP INDEX IF EXISTS idx_toc_entries_master_page;
DROP INDEX IF EXISTS idx_toc_entries_book_level_sort;
DROP INDEX IF EXISTS idx_book_pages_leak_book_mp;
DROP INDEX IF EXISTS idx_book_pages_book_printed_mp;
DROP INDEX IF EXISTS idx_sources_edition_divider;

DROP TABLE IF EXISTS toc_entries;
DROP TABLE IF EXISTS book_pages;
DROP TABLE IF EXISTS sources;
DROP TABLE IF EXISTS schema_migrations;
