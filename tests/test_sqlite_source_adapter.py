"""Guard the SQLite adapter query against the upstream job_enrichments schema."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from mexico_linkedin_jobs_portfolio.config import UpstreamWorkspaceConfig
from mexico_linkedin_jobs_portfolio.sources import SQLiteSourceAdapter

# Current upstream schema (LinkedInWebScraper infra/storage/models.py): the
# enrichment columns were renamed off the openai_* prefix, so a stale column in
# the adapter query fails the whole publish run with sqlite3.OperationalError.
_SCHEMA = """
CREATE TABLE scrape_runs (
    id TEXT PRIMARY KEY, position TEXT, location TEXT, enrichment_provider TEXT,
    started_at TEXT, finished_at TEXT
);
CREATE TABLE jobs (
    job_id TEXT PRIMARY KEY, title TEXT, company TEXT, location TEXT, url TEXT,
    last_seen_at TEXT
);
CREATE TABLE job_snapshots (
    id INTEGER PRIMARY KEY, run_id TEXT, job_id TEXT, snapshot_order INTEGER,
    title TEXT, company TEXT, location TEXT, remote TEXT, url TEXT, row_json TEXT,
    created_at TEXT
);
CREATE TABLE job_enrichments (
    id INTEGER PRIMARY KEY, run_id TEXT, job_id TEXT, short_description TEXT,
    tech_stack TEXT, years_of_experience TEXT, minimum_level_of_studies TEXT,
    english_requirement TEXT, enrichment_model TEXT, enrichment_response_id TEXT,
    raw_payload_json TEXT, created_at TEXT
);
INSERT INTO scrape_runs VALUES
    ('run-1', 'Data Scientist', 'Monterrey', 'anthropic', '2026-12-01T00:00:00Z', '2026-12-01T01:00:00Z');
INSERT INTO jobs VALUES ('job-1', 'Data Scientist', 'Acme', 'Monterrey, NL, Mexico', 'https://x', '2026-12-01T01:00:00Z');
INSERT INTO job_snapshots VALUES
    (1, 'run-1', 'job-1', 1, 'Data Scientist', 'Acme', 'Monterrey, NL, Mexico', 'Hybrid',
     'https://x', '{"Title": "Data Scientist", "TechStack": "Python"}', '2026-12-01T01:00:00Z');
INSERT INTO job_enrichments VALUES
    (1, 'run-1', 'job-1', 'Builds models', 'Python', '3', 'Bachelor', 'yes',
     'claude-haiku-5-5', 'resp-1', '{}', '2026-12-01T01:00:00Z');
"""


def test_adapter_loads_current_upstream_schema(tmp_path: Path) -> None:
    sqlite_path = tmp_path / "state" / "linkedin_jobs.sqlite"
    sqlite_path.parent.mkdir(parents=True)
    with sqlite3.connect(sqlite_path) as connection:
        connection.executescript(_SCHEMA)

    workspace = UpstreamWorkspaceConfig(root=tmp_path, source_mode="sqlite")
    observations, entities, summary = SQLiteSourceAdapter().load(workspace)

    assert summary.status == "sqlite_loaded"
    assert [(o.job_id, o.search_title) for o in observations] == [("job-1", "Data Scientist")]
    assert entities[0].tech_stack == ("Python",)
