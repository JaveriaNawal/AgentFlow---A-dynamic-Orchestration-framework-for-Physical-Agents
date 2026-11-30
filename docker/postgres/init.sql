-- Runs once when the database volume is first created.
-- pgvector is used later for agent memory and menu search.
CREATE EXTENSION IF NOT EXISTS vector;
