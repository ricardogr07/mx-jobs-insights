"""A narration provider outage must not take the published site offline-stale.

Run 52409232497 computed every metric and chart, then failed because the provider
refused on a billing error, so Pages never deployed and the public site went stale
while a usable cached narrative sat on disk. These tests pin the two halves of the
fix: fall back to that cache when it exists, keep the hard failure when it does not.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from mexico_linkedin_jobs_portfolio.config import ReportConfig
from mexico_linkedin_jobs_portfolio.reporting import ReportPipeline
from mexico_linkedin_jobs_portfolio.reporting.narrative_cache import narrative_to_dict
from tests.test_reporting_pipeline import StubNarrationClient, write_curated_fixture

_PERIOD = ("monthly", "2026-03", date(2026, 4, 1))


class RefusingNarrationClient:
    """Stand in for a provider that refuses every request, as a dead key does."""

    def __init__(self) -> None:
        self.call_count = 0

    def generate_bilingual_narrative(self, metrics):
        self.call_count += 1
        raise RuntimeError(
            "Anthropic Messages API request failed: "
            '{"type":"error","error":{"type":"invalid_request_error",'
            '"message":"Your credit balance is too low to access the Anthropic API"}}'
        )


def _config(
    *, curated_root: Path, output_root: Path, cache_root: Path | None = None
) -> ReportConfig:
    cadence, _period_id, as_of = _PERIOD
    return ReportConfig(
        cadence=cadence,
        as_of_date=as_of,
        curated_root=curated_root,
        output_root=output_root,
        dry_run=False,
        llm_provider="anthropic",
        anthropic_api_key="test-key",
        anthropic_model="claude-sonnet-5",
        public_key_salt="test-salt",
        narrative_cache_root=cache_root,
    )


def _seed_cache(cache_root: Path, *, provider: str = "anthropic") -> Path:
    """Write a cache entry for the period under a metrics hash that cannot match.

    The hash is the point: a real outage happens on a period whose metrics have moved
    on, so an exact-match read finds nothing and only the stale read can recover it.
    """

    cadence, period_id, _as_of = _PERIOD
    narrative = StubNarrationClient().generate_bilingual_narrative(
        type("_M", (), {"narrative_payload": staticmethod(lambda: {})})()
    )
    path = cache_root / provider / cadence / f"{period_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "metrics_hash": "stale-hash-that-cannot-match",
                "narrative": narrative_to_dict(narrative),
            },
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return path


def test_provider_failure_falls_back_to_the_cached_narrative(tmp_path: Path) -> None:
    curated_root = write_curated_fixture(tmp_path)
    cache_root = tmp_path / "narratives"
    _seed_cache(cache_root)
    client = RefusingNarrationClient()

    summary, exit_code = ReportPipeline(narration_client=client).run(
        _config(
            curated_root=curated_root,
            output_root=tmp_path / "reports",
            cache_root=cache_root,
        )
    )

    assert client.call_count == 1, "the provider was not actually attempted"
    # Zero, not one: the deploy has to run. The job goes red in a later workflow step.
    assert exit_code == 0
    assert summary.status == "report_written"
    assert summary.narration_status == "stale"

    assert summary.metrics_path is not None and summary.metrics_path.is_file()
    assert summary.public_csv_path is not None and summary.public_csv_path.is_file()
    assert summary.markdown_paths is not None
    markdown_text = summary.markdown_paths["en"].read_text(encoding="utf-8")
    assert "Weekly demand stayed concentrated in two cities." in markdown_text

    notes = "\n".join(summary.notes)
    assert "credit balance is too low" in notes, "the real cause must stay in the summary"
    assert "monthly period 2026-03" in notes, "the note must name the period it reused"

    # The run summary on disk is what the workflow reads back to decide the job outcome.
    assert summary.run_summary_path is not None
    persisted = json.loads(summary.run_summary_path.read_text(encoding="utf-8"))
    assert persisted["narration_status"] == "stale"


def test_provider_failure_without_a_cache_still_fails_hard(tmp_path: Path) -> None:
    curated_root = write_curated_fixture(tmp_path)
    client = RefusingNarrationClient()

    summary, exit_code = ReportPipeline(narration_client=client).run(
        _config(
            curated_root=curated_root,
            output_root=tmp_path / "reports-empty",
            cache_root=tmp_path / "narratives-empty",
        )
    )

    assert client.call_count == 1
    assert exit_code == 1
    assert summary.status == "report_narration_failed"
    assert summary.narration_status == "failed"
    assert summary.metrics_path is None, "nothing may be published without a narrative"
    assert "credit balance is too low" in "\n".join(summary.notes)


def test_provider_failure_without_a_configured_cache_fails_hard(tmp_path: Path) -> None:
    """No cache root at all means no CachingNarrationClient, so there is nothing to reuse."""

    curated_root = write_curated_fixture(tmp_path)
    client = RefusingNarrationClient()

    summary, exit_code = ReportPipeline(narration_client=client).run(
        _config(curated_root=curated_root, output_root=tmp_path / "reports-nocache")
    )

    assert exit_code == 1
    assert summary.narration_status == "failed"


def test_a_matching_cache_entry_is_still_served_without_calling_the_provider(
    tmp_path: Path,
) -> None:
    """The stale path must not mask the normal one: an exact hit never reaches the provider."""

    curated_root = write_curated_fixture(tmp_path)
    cache_root = tmp_path / "narratives-hit"
    client = StubNarrationClient()
    config = _config(
        curated_root=curated_root,
        output_root=tmp_path / "reports-hit",
        cache_root=cache_root,
    )

    first_summary, first_exit = ReportPipeline(narration_client=client).run(config)
    assert first_exit == 0
    assert first_summary.narration_status == "generated"
    assert client.call_count == 1

    second_summary, second_exit = ReportPipeline(narration_client=client).run(config)
    assert second_exit == 0
    assert second_summary.narration_status == "generated", "a cache hit is not stale"
    assert client.call_count == 1, "the provider was called again despite a matching entry"
