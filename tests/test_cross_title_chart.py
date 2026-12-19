"""Tests for the cross-title comparison chart (mx-jobs-insights#21)."""

from __future__ import annotations

from datetime import date

import pytest

from mexico_linkedin_jobs_portfolio.analytics import charts
from mexico_linkedin_jobs_portfolio.models import DimensionCount, PeriodWindow, ReportMetrics

pytestmark = pytest.mark.skipif(not charts.HAS_PLOTLY, reason="plotly is not installed")


def _metrics(
    job_count: int,
    tech: tuple[DimensionCount, ...],
    english: tuple[DimensionCount, ...],
    experience: tuple[DimensionCount, ...],
) -> ReportMetrics:
    return ReportMetrics(
        period=PeriodWindow(
            cadence="weekly",
            period_id="2026-W51",
            label="Week 51 2026",
            start_date=date(2026, 12, 14),
            end_date=date(2026, 12, 20),
            reference_date=date(2026, 12, 20),
        ),
        observation_count=job_count * 2,
        job_count=job_count,
        source_run_count=1,
        city_counts=(),
        remote_type_counts=(),
        seniority_counts=(),
        employment_type_counts=(),
        industry_counts=(),
        english_requirement_counts=english,
        experience_bucket_counts=experience,
        tech_stack_counts=tech,
        top_company_counts=(),
    )


@pytest.fixture
def two_title_fixture() -> tuple[tuple[str, ReportMetrics], ...]:
    """A thin title (12 jobs) next to a larger one, so shares -- not raw counts -- compare."""
    data_scientist = _metrics(
        job_count=100,
        tech=(DimensionCount("Python", 80), DimensionCount("SQL", 60)),
        english=(DimensionCount("Required", 70), DimensionCount("Not required", 30)),
        experience=(DimensionCount("2-3 years", 60), DimensionCount("0-1 years", 40)),
    )
    fde = _metrics(
        job_count=12,
        tech=(DimensionCount("Python", 6), DimensionCount("SQL", 3)),
        english=(DimensionCount("Required", 9), DimensionCount("Not required", 3)),
        experience=(DimensionCount("4-5 years", 8), DimensionCount("2-3 years", 4)),
    )
    return (("Data Scientist", data_scientist), ("Forward Deployed Engineer", fde))


def test_cross_title_chart_builds_three_subplots(two_title_fixture) -> None:
    fig = charts.create_cross_title_comparison_chart(two_title_fixture, locale="en")
    assert fig is not None
    assert len(fig.data) > 0
    # one bar trace per title per subplot: 2 titles x 3 dimensions = 6 traces
    assert len(fig.data) == 6


def test_cross_title_chart_uses_shares_not_raw_counts(two_title_fixture) -> None:
    """The thin title (12 jobs) must not be swamped on-axis by the larger title's raw counts."""
    fig = charts.create_cross_title_comparison_chart(two_title_fixture, locale="en")

    english_traces = [
        trace for trace in fig.data if trace.x == ("Required",) or list(trace.x) == ["Required"]
    ]
    assert len(english_traces) == 2
    shares = {trace.name: trace.y[0] for trace in english_traces}
    # Both titles have ~75% English-required share despite 100 vs 12 raw job counts.
    assert shares["Data Scientist"] == 70.0
    assert shares["Forward Deployed Engineer"] == 75.0


def test_cross_title_chart_empty_for_single_title() -> None:
    single = (("Data Scientist", _metrics(10, (), (), ())),)
    fig = charts.create_cross_title_comparison_chart(single, locale="en")
    assert fig is not None
    assert len(fig.data) == 0


def test_cross_title_chart_empty_for_no_titles() -> None:
    fig = charts.create_cross_title_comparison_chart((), locale="en")
    assert fig is not None
    assert len(fig.data) == 0


def test_cross_title_chart_handles_zero_job_count_title() -> None:
    """A title with zero jobs must not raise a division error."""
    zero = _metrics(0, (), (), ())
    nonzero = _metrics(10, (DimensionCount("Python", 5),), (), ())
    fig = charts.create_cross_title_comparison_chart(
        (("Empty Title", zero), ("Real Title", nonzero))
    )
    assert fig is not None


def test_cross_title_chart_es_locale_titles(two_title_fixture) -> None:
    fig = charts.create_cross_title_comparison_chart(two_title_fixture, locale="es")
    assert fig is not None
    assert len(fig.data) == 6


if __name__ == "__main__":
    fixture = (
        (
            "Data Scientist",
            _metrics(100, (DimensionCount("Python", 80),), (DimensionCount("Required", 70),), ()),
        ),
        ("FDE", _metrics(12, (DimensionCount("Python", 6),), (DimensionCount("Required", 9),), ())),
    )
    result = charts.create_cross_title_comparison_chart(fixture)
    assert len(result.data) == 6
    print("cross-title chart self-check passed")
