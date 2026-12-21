"""Generic mssql source adapter for LinkedInWebScraper persisted scrape state.

Reads the same 4-table shape as sqlite.py, over any mssql+pyodbc:// endpoint. The
actual host (homelab k8s, a dev container, or anything else) is an infra decision
made outside this adapter; this file only knows how to talk to mssql generically.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from mexico_linkedin_jobs_portfolio.config import UpstreamWorkspaceConfig
from mexico_linkedin_jobs_portfolio.config.upstream import MSSQL_URL_ENV
from mexico_linkedin_jobs_portfolio.models import (
    CanonicalEntityRecord,
    CanonicalObservationRecord,
    IngestionRunSummary,
)
from mexico_linkedin_jobs_portfolio.sources.base import SourceAdapter
from mexico_linkedin_jobs_portfolio.sources.sqlite import (
    _REQUIRED_TABLES,
    derive_observed_date,
    first_non_empty,
    normalize_text,
    parse_boolish,
    parse_date,
    parse_first_float,
    parse_row_payload,
    parse_tech_stack,
    split_location,
)

if TYPE_CHECKING:
    from sqlalchemy import Connection

# Same shape as sqlite.py's _SQLITE_LOAD_QUERY: identical columns, joins, and
# ordering so both adapters feed the canonical model the same way. ANSI SQL only,
# so it runs unchanged against mssql.
_MSSQL_LOAD_QUERY = """
SELECT
    js.run_id,
    js.job_id,
    js.snapshot_order,
    js.title AS snapshot_title,
    js.company AS snapshot_company,
    js.location AS snapshot_location,
    js.remote AS snapshot_remote,
    js.url AS snapshot_url,
    js.row_json,
    js.created_at AS snapshot_created_at,
    sr.position AS run_position,
    sr.location AS run_location,
    sr.started_at AS run_started_at,
    sr.finished_at AS run_finished_at,
    j.title AS job_title,
    j.company AS job_company,
    j.location AS job_location,
    j.url AS job_url,
    j.last_seen_at AS job_last_seen_at,
    je.short_description,
    je.tech_stack,
    je.years_of_experience,
    je.minimum_level_of_studies,
    je.english_requirement,
    je.raw_payload_json
FROM job_snapshots AS js
JOIN scrape_runs AS sr
    ON sr.id = js.run_id
LEFT JOIN jobs AS j
    ON j.job_id = js.job_id
LEFT JOIN job_enrichments AS je
    ON je.run_id = js.run_id AND je.job_id = js.job_id
ORDER BY COALESCE(sr.finished_at, sr.started_at, js.created_at), js.run_id, js.snapshot_order, js.job_id
"""

_STREAM_BATCH_SIZE = 500


class MssqlSourceAdapter(SourceAdapter):
    """Read LinkedInWebScraper mssql state into canonical portfolio records.

    Streams rows via SQLAlchemy's `yield_per`/`stream_results` instead of a single
    unbounded `fetchall()`, so arbitrarily large upstream tables cannot blow up
    process memory the way the sqlite adapter's fetchall would.
    """

    mode = "mssql"

    def is_available(self, workspace: UpstreamWorkspaceConfig) -> bool:
        return bool(self._connection_url())

    def load(
        self,
        workspace: UpstreamWorkspaceConfig,
    ) -> tuple[list[CanonicalObservationRecord], list[CanonicalEntityRecord], IngestionRunSummary]:
        connection_url = self._connection_url()
        if not connection_url:
            raise RuntimeError(f"mssql source requires {MSSQL_URL_ENV} to be set.")

        try:
            from sqlalchemy import create_engine
        except ImportError as exc:  # pragma: no cover - exercised via mssql extra in CI.
            raise RuntimeError(
                "mssql source requires the 'mssql' extra: pip install '.[mssql]'."
            ) from exc

        engine = create_engine(connection_url)
        try:
            with engine.connect() as connection:
                missing_tables = self._missing_tables(connection)
                if missing_tables:
                    raise RuntimeError(
                        "mssql source is missing required tables: "
                        + ", ".join(sorted(missing_tables))
                    )
                observations, entities_by_job_id = self._stream_records(connection)
        finally:
            engine.dispose()

        notes = [
            f"Loaded {len(observations)} job snapshot rows from mssql.",
            "Entity projection keeps the latest ordered row per job ID.",
            f"Rows were streamed in batches of {_STREAM_BATCH_SIZE}, not fetched unbounded.",
        ]
        if observations:
            notes.append(
                f"Observed date range spans {observations[0].observed_at.isoformat()} to {observations[-1].observed_at.isoformat()}."
            )

        summary = IngestionRunSummary(
            command_name="mssql_adapter",
            source_mode="mssql",
            upstream_root=workspace.resolved_root(),
            dry_run=True,
            resolved_source_mode="mssql",
            observation_count=len(observations),
            entity_count=len(entities_by_job_id),
            status="mssql_loaded",
            notes=tuple(notes),
        )
        return observations, list(entities_by_job_id.values()), summary

    @staticmethod
    def _connection_url() -> str | None:
        return os.environ.get(MSSQL_URL_ENV) or None

    @staticmethod
    def _missing_tables(connection: Connection) -> set[str]:
        from sqlalchemy import text

        rows = connection.execute(
            text("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES")
        ).fetchall()
        available = {row[0] for row in rows}
        return set(_REQUIRED_TABLES) - available

    @staticmethod
    def _stream_records(
        connection: Connection,
    ) -> tuple[list[CanonicalObservationRecord], dict[str, CanonicalEntityRecord]]:
        from sqlalchemy import text

        observations: list[CanonicalObservationRecord] = []
        entities_by_job_id: dict[str, CanonicalEntityRecord] = {}

        result = connection.execution_options(stream_results=True).execute(text(_MSSQL_LOAD_QUERY))
        for row in result.yield_per(_STREAM_BATCH_SIZE):
            mapping = row._mapping
            payload = parse_row_payload(mapping["row_json"])
            location_text = first_non_empty(
                mapping["snapshot_location"],
                mapping["job_location"],
                payload.get("Location"),
                mapping["run_location"],
            )
            city, state, country = split_location(location_text)
            reported_date = parse_date(payload.get("DatePosted"))
            observed_at = derive_observed_date(
                mapping["run_finished_at"],
                mapping["run_started_at"],
                mapping["snapshot_created_at"],
                reported_date,
            )

            job_id = mapping["job_id"]
            observations.append(
                CanonicalObservationRecord(
                    job_id=job_id,
                    observed_at=observed_at,
                    source_mode="mssql",
                    city=city,
                    title=first_non_empty(
                        mapping["snapshot_title"], mapping["job_title"], payload.get("Title")
                    )
                    or "Unknown title",
                    state=state,
                    country=country,
                    reported_date=reported_date,
                    source_run_id=mapping["run_id"],
                    remote_type=normalize_text(
                        first_non_empty(mapping["snapshot_remote"], payload.get("Remote"))
                    ),
                    seniority_level=normalize_text(payload.get("SeniorityLevel")),
                    employment_type=normalize_text(payload.get("EmploymentType")),
                    search_title=normalize_text(mapping["run_position"]),
                )
            )

            entities_by_job_id[job_id] = CanonicalEntityRecord(
                job_id=job_id,
                canonical_title=first_non_empty(
                    mapping["job_title"], mapping["snapshot_title"], payload.get("Title")
                )
                or "Unknown title",
                company_name=normalize_text(
                    first_non_empty(
                        mapping["job_company"], mapping["snapshot_company"], payload.get("Company")
                    )
                ),
                job_url=normalize_text(
                    first_non_empty(mapping["job_url"], mapping["snapshot_url"], payload.get("Url"))
                ),
                description_text=normalize_text(
                    first_non_empty(payload.get("Description"), mapping["short_description"])
                ),
                industry=normalize_text(payload.get("Industries")),
                english_required=parse_boolish(
                    first_non_empty(mapping["english_requirement"], payload.get("English"))
                ),
                minimum_years_experience=parse_first_float(
                    first_non_empty(
                        payload.get("MinYoE"), mapping["years_of_experience"], payload.get("YoE")
                    )
                ),
                tech_stack=parse_tech_stack(
                    first_non_empty(mapping["tech_stack"], payload.get("TechStack"))
                ),
            )

        return observations, entities_by_job_id
