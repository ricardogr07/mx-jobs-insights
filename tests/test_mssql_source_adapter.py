"""Contract coverage for the mssql source adapter against a real mssql server.

Skipped unless MX_JOBS_MSSQL_URL points at a reachable mssql instance (a
mssql+pyodbc:// URL) -- the same env var the adapter itself reads at runtime.
CI supplies this via a mcr.microsoft.com/mssql/server service container; locally
it is opt-in, so the suite does not hard-fail for every dev without docker running.

WARNING: this suite drops and recreates the 4 upstream tables against that URL
before each test. Point it only at a disposable dev/CI database, never a shared
or production instance.
"""

from __future__ import annotations

import os

import pytest

from mexico_linkedin_jobs_portfolio.config import UpstreamWorkspaceConfig
from mexico_linkedin_jobs_portfolio.config.upstream import MSSQL_URL_ENV
from mexico_linkedin_jobs_portfolio.sources import MssqlSourceAdapter, resolve_source_mode

pytestmark = pytest.mark.skipif(
    not os.environ.get(MSSQL_URL_ENV),
    reason=f"set {MSSQL_URL_ENV} to a mssql+pyodbc:// URL to run mssql source tests",
)

# Mirrors the upstream schema guarded by test_sqlite_source_adapter.py, in T-SQL syntax.
_SCHEMA_TABLES = ("job_enrichments", "job_snapshots", "jobs", "scrape_runs")
_DDL = """
CREATE TABLE scrape_runs (
    id NVARCHAR(64) PRIMARY KEY, position NVARCHAR(200), location NVARCHAR(200),
    enrichment_provider NVARCHAR(50), started_at NVARCHAR(50), finished_at NVARCHAR(50)
);
CREATE TABLE jobs (
    job_id NVARCHAR(64) PRIMARY KEY, title NVARCHAR(200), company NVARCHAR(200),
    location NVARCHAR(200), url NVARCHAR(500), last_seen_at NVARCHAR(50)
);
CREATE TABLE job_snapshots (
    id INT IDENTITY PRIMARY KEY, run_id NVARCHAR(64), job_id NVARCHAR(64), snapshot_order INT,
    title NVARCHAR(200), company NVARCHAR(200), location NVARCHAR(200), remote NVARCHAR(50),
    url NVARCHAR(500), row_json NVARCHAR(MAX), created_at NVARCHAR(50)
);
CREATE TABLE job_enrichments (
    id INT IDENTITY PRIMARY KEY, run_id NVARCHAR(64), job_id NVARCHAR(64),
    short_description NVARCHAR(MAX), tech_stack NVARCHAR(500), years_of_experience NVARCHAR(50),
    minimum_level_of_studies NVARCHAR(200), english_requirement NVARCHAR(50),
    enrichment_model NVARCHAR(100), enrichment_response_id NVARCHAR(100),
    raw_payload_json NVARCHAR(MAX), created_at NVARCHAR(50)
);
"""


def _fresh_schema() -> None:
    from sqlalchemy import create_engine, text

    engine = create_engine(os.environ[MSSQL_URL_ENV])
    try:
        with engine.begin() as connection:
            # Isolate this test run: a mssql instance is one shared database, not a
            # throwaway file like the sqlite tests get, so reset the schema first.
            #
            # WARNING: MX_JOBS_MSSQL_URL must point at a disposable dev/CI database
            # used only by this test suite, never a shared or production instance.
            for table in _SCHEMA_TABLES:
                connection.execute(text(f"IF OBJECT_ID('{table}') IS NOT NULL DROP TABLE {table}"))
            for statement in _DDL.split(";"):
                if statement.strip():
                    connection.execute(text(statement))
            connection.execute(
                text(
                    "INSERT INTO scrape_runs VALUES "
                    "('run-1', 'Data Scientist', 'Monterrey', 'anthropic', "
                    "'2026-12-01T00:00:00Z', '2026-12-01T01:00:00Z')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO jobs VALUES "
                    "('job-1', 'Data Scientist', 'Acme', 'Monterrey, NL, Mexico', "
                    "'https://x', '2026-12-01T01:00:00Z')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO job_snapshots "
                    "(run_id, job_id, snapshot_order, title, company, location, remote, url, "
                    "row_json, created_at) VALUES "
                    "('run-1', 'job-1', 1, 'Data Scientist', 'Acme', 'Monterrey, NL, Mexico', "
                    "'Hybrid', 'https://x', "
                    '\'{"Title": "Data Scientist", "TechStack": "Python"}\', '
                    "'2026-12-01T01:00:00Z')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO job_enrichments "
                    "(run_id, job_id, short_description, tech_stack, years_of_experience, "
                    "minimum_level_of_studies, english_requirement, enrichment_model, "
                    "enrichment_response_id, raw_payload_json, created_at) VALUES "
                    "('run-1', 'job-1', 'Builds models', 'Python', '3', 'Bachelor', 'yes', "
                    "'claude-haiku-5-5', 'resp-1', '{}', '2026-12-01T01:00:00Z')"
                )
            )
    finally:
        engine.dispose()


def test_mssql_adapter_streams_current_upstream_schema() -> None:
    _fresh_schema()
    workspace = UpstreamWorkspaceConfig(source_mode="mssql")

    adapter = MssqlSourceAdapter()
    assert adapter.is_available(workspace) is True

    observations, entities, summary = adapter.load(workspace)

    assert summary.status == "mssql_loaded"
    assert [(o.job_id, o.search_title) for o in observations] == [("job-1", "Data Scientist")]
    assert entities[0].tech_stack == ("Python",)
    assert any("streamed in batches" in note for note in summary.notes)


def test_mssql_adapter_rejects_schema_missing_required_tables() -> None:
    from sqlalchemy import create_engine, text

    engine = create_engine(os.environ[MSSQL_URL_ENV])
    try:
        with engine.begin() as connection:
            for table in _SCHEMA_TABLES:
                connection.execute(text(f"IF OBJECT_ID('{table}') IS NOT NULL DROP TABLE {table}"))
    finally:
        engine.dispose()

    with pytest.raises(RuntimeError, match="missing required tables"):
        MssqlSourceAdapter().load(UpstreamWorkspaceConfig(source_mode="mssql"))


def test_resolve_source_mode_requires_explicit_mssql_request() -> None:
    """mssql never wins auto resolution: it is a production/infra choice, not a dev default."""

    assert (
        resolve_source_mode(
            "auto", sqlite_available=False, exports_available=False, mssql_available=True
        )
        is None
    )
    assert (
        resolve_source_mode(
            "mssql", sqlite_available=False, exports_available=False, mssql_available=True
        )
        == "mssql"
    )
