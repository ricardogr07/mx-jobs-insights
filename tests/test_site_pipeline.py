from __future__ import annotations

import csv
import json
from datetime import date
from pathlib import Path

from mexico_linkedin_jobs_portfolio.analytics import (
    JoinedObservationRecord,
    build_title_report_metrics,
    resolve_closed_period,
)
from mexico_linkedin_jobs_portfolio.config import SiteConfig
from mexico_linkedin_jobs_portfolio.interfaces.cli.main import main
from mexico_linkedin_jobs_portfolio.presentation import ReportArtifactIndexReader, SitePipeline
from tests.presentation_fixtures import write_report_fixtures


def test_report_artifact_index_reader_discovers_weekly_and_monthly_reports(tmp_path: Path) -> None:
    _, report_root = write_report_fixtures(tmp_path)

    report_index = ReportArtifactIndexReader().load(report_root)

    assert report_index.report_count == 2
    assert report_index.latest_monthly is not None
    assert report_index.latest_weekly is not None
    assert report_index.latest_monthly.period_id == "2026-03"
    assert report_index.latest_weekly.period_id == "2026-W13"


def test_site_pipeline_dry_run_summarizes_public_index(tmp_path: Path) -> None:
    _, report_root = write_report_fixtures(tmp_path)
    docs_root = tmp_path / "docs"

    summary, exit_code = SitePipeline().run(
        SiteConfig(
            report_root=report_root,
            docs_root=docs_root,
            dry_run=True,
        )
    )

    assert exit_code == 0
    assert summary.status == "site_dry_run_ready"
    assert summary.report_count == 2
    assert summary.latest_monthly_period_id == "2026-03"
    assert summary.latest_weekly_period_id == "2026-W13"
    assert summary.generated_page_count == 0
    assert not docs_root.exists()


def test_site_pipeline_write_generates_pages_and_public_assets(tmp_path: Path) -> None:
    _, report_root = write_report_fixtures(tmp_path)
    docs_root = tmp_path / "docs"

    summary, exit_code = SitePipeline().run(
        SiteConfig(
            report_root=report_root,
            docs_root=docs_root,
            dry_run=False,
        )
    )

    assert exit_code == 0
    assert summary.status == "site_written"
    assert summary.generated_page_count == 7
    assert summary.copied_asset_count == 6
    assert (docs_root / "index.md").is_file()
    assert (docs_root / "public" / "weekly" / "index.md").is_file()
    assert (docs_root / "public" / "monthly" / "index.md").is_file()
    assert (docs_root / "public" / "downloads" / "index.md").is_file()
    assert (docs_root / "public" / "methodology.md").is_file()
    assert (docs_root / "public" / "weekly" / "2026-W13.md").is_file()
    assert (docs_root / "public" / "monthly" / "2026-03.md").is_file()

    copied_csv = docs_root / "public" / "assets" / "monthly" / "2026-03" / "public_jobs.csv"
    copied_html = docs_root / "public" / "assets" / "monthly" / "2026-03" / "report.en.html"
    assert copied_csv.is_file()
    assert copied_html.is_file()
    assert not (docs_root / "public" / "assets" / "monthly" / "2026-03" / "metrics.json").exists()

    with copied_csv.open("r", encoding="utf-8", newline="") as handle:
        header = next(csv.reader(handle))
    assert "company_name" not in header
    assert "job_url" not in header
    assert "description_text" not in header

    # Pages are now split per locale: the English default at index.md and the Spanish
    # variant at index.es.md, which the mkdocs-static-i18n toggle switches between.
    landing_text = (docs_root / "index.md").read_text(encoding="utf-8")
    assert "Latest Monthly Report" in landing_text
    assert "Portafolio de Vacantes de LinkedIn en Mexico" not in landing_text

    es_landing_text = (docs_root / "index.es.md").read_text(encoding="utf-8")
    assert "Portafolio de Vacantes de LinkedIn en Mexico" in es_landing_text
    assert "Reporte Mensual Mas Reciente" in es_landing_text


def test_period_page_publishes_every_enrichment_dimension(tmp_path: Path) -> None:
    """The enrichment fields are computed into metrics.json, so the page must show them.

    English requirement and experience buckets were silently absent from the
    published pages while tech stack was rendered, which made two thirds of the
    enrichment invisible to a reader.
    """

    _, report_root = write_report_fixtures(tmp_path)
    docs_root = tmp_path / "docs"

    _, exit_code = SitePipeline().run(
        SiteConfig(report_root=report_root, docs_root=docs_root, dry_run=False)
    )

    assert exit_code == 0
    page_text = (docs_root / "public" / "monthly" / "2026-03.md").read_text(encoding="utf-8")
    for heading in (
        "Cities",
        "Remote type",
        "Seniority",
        "Employment type",
        "English requirement",
        "Experience buckets",
        "Top tech stack terms",
        "Top companies",
    ):
        assert heading in page_text, f"period page is missing the {heading!r} section"


def test_period_page_renders_combined_and_per_title_groups_in_both_locales(
    tmp_path: Path,
) -> None:
    """The fixture covers two search titles, so each period page carries three groups.

    Collection loss differs per title, so a per-title heading without its denominator
    would let a coverage gap read as a market gap. The counts must be on the page.
    """

    _, report_root = write_report_fixtures(tmp_path)
    docs_root = tmp_path / "docs"

    _, exit_code = SitePipeline().run(
        SiteConfig(report_root=report_root, docs_root=docs_root, dry_run=False)
    )

    assert exit_code == 0
    en_text = (docs_root / "public" / "monthly" / "2026-03.md").read_text(encoding="utf-8")
    es_text = (docs_root / "public" / "monthly" / "2026-03.es.md").read_text(encoding="utf-8")

    # combined group stays first and unchanged
    assert en_text.index("## Cities") < en_text.index("## Breakdown by search title")
    # one group per title, each carrying the counts it rests on
    assert "### AI/ML Engineer (Jobs: 1, Observations: 2)" in en_text
    assert "### Data Scientist (Jobs: 1, Observations: 2)" in en_text
    assert "### AI/ML Engineer (Vacantes: 1, Observaciones: 2)" in es_text
    assert "### Data Scientist (Vacantes: 1, Observaciones: 2)" in es_text
    assert "Desglose por titulo de busqueda" in es_text
    # per-title dimensions nest under the title heading
    assert "#### Cities" in en_text
    assert "#### Ciudades" in es_text


def test_build_title_report_metrics_omits_single_title_and_empty_periods() -> None:
    """A single-title period renders combined-only, and a title with no jobs is dropped."""

    period = resolve_closed_period("monthly", date(2026, 4, 1))

    def record(job_id: str, search_title: str | None, observed_at: date):
        return JoinedObservationRecord(
            job_id=job_id,
            observed_at=observed_at,
            reported_date=observed_at,
            title="Data Scientist",
            city="Monterrey",
            state="Nuevo Leon",
            country="Mexico",
            source_run_id="run-1",
            remote_type="Remote",
            seniority_level="Senior level",
            employment_type="Full-time",
            company_name=None,
            job_url=None,
            description_text=None,
            industry=None,
            english_required=None,
            minimum_years_experience=None,
            tech_stack=(),
            search_title=search_title,
        )

    one_title = (record("job-1", "Data Scientist", date(2026, 3, 10)),)
    assert build_title_report_metrics(one_title, period) == ()

    # CSV-sourced rows carry no search title, so they never form a group
    assert build_title_report_metrics((record("job-1", None, date(2026, 3, 10)),), period) == ()

    # the second title falls outside the period, so only one group has jobs and the
    # per-title cut collapses back to combined-only rather than rendering an empty one
    mixed = (
        record("job-1", "Data Scientist", date(2026, 3, 10)),
        record("job-2", "AI/ML Engineer", date(2026, 5, 10)),
    )
    assert build_title_report_metrics(mixed, period) == ()

    both_in_period = (
        record("job-1", "Data Scientist", date(2026, 3, 10)),
        record("job-2", "AI/ML Engineer", date(2026, 3, 11)),
    )
    assert [title for title, _ in build_title_report_metrics(both_in_period, period)] == [
        "AI/ML Engineer",
        "Data Scientist",
    ]


def test_site_pipeline_handles_empty_archive_root(tmp_path: Path) -> None:
    report_root = tmp_path / "reports"
    docs_root = tmp_path / "docs"
    report_root.mkdir()

    summary, exit_code = SitePipeline().run(
        SiteConfig(
            report_root=report_root,
            docs_root=docs_root,
            dry_run=True,
        )
    )

    assert exit_code == 1
    assert summary.status == "site_index_empty"


def test_cli_site_dry_run_outputs_summary(capsys, tmp_path: Path) -> None:
    _, report_root = write_report_fixtures(tmp_path)
    docs_root = tmp_path / "docs"

    exit_code = main(
        [
            "site",
            "--report-root",
            str(report_root),
            "--docs-root",
            str(docs_root),
            "--dry-run",
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert payload["status"] == "site_dry_run_ready"
    assert payload["latest_monthly_period_id"] == "2026-03"
    assert payload["latest_weekly_period_id"] == "2026-W13"
    assert payload["report_count"] == 2
