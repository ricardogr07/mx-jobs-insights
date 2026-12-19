"""Chart generation for report visualizations using Plotly and Folium."""

from __future__ import annotations

import base64
import multiprocessing
import os
from io import BytesIO
from typing import Any

try:
    import plotly.graph_objects as go

    HAS_PLOTLY = True
except ImportError:
    HAS_PLOTLY = False
    go = None  # type: ignore

from mexico_linkedin_jobs_portfolio.models import ReportMetrics

# Kaleido needs a headless Chrome; without one it hangs rather than raising.
# Cap every export so a missing or wedged browser costs one chart, not the run.
CHART_EXPORT_TIMEOUT_SECONDS = float(os.environ.get("MX_JOBS_CHART_EXPORT_TIMEOUT", "60"))

# One timeout proves the backend is unusable for this process, so later exports
# skip straight to no-image instead of paying the timeout again.
# ponytail: process-global, reset with reset_export_backend(); make it
# per-backend only if a second rasterizer is ever added.
_export_backend_wedged = False


def _mark_export_backend_wedged() -> None:
    global _export_backend_wedged
    _export_backend_wedged = True


def reset_export_backend() -> None:
    """Re-enable exports after a timeout disabled them (tests, long-lived hosts)."""

    global _export_backend_wedged
    _export_backend_wedged = False


# Mexican city coordinates (latitude, longitude) for mapping
_CITY_COORDINATES = {
    "Mexico City": (19.4326, -99.1332),
    "Monterrey": (25.6866, -100.3161),
    "Guadalajara": (20.6596, -103.3496),
    "Cancún": (21.1629, -87.0739),
    "Playa del Carmen": (20.6379, -87.0739),
    "Querétaro": (20.5890, -100.4900),
    "Puebla": (19.0327, -98.2349),
    "León": (21.1344, -101.6821),
    "Tijuana": (32.5149, -117.0382),
    "Mérida": (20.9674, -89.6238),
    "Toluca": (19.2826, -99.6589),
    "Hermosillo": (29.0729, -110.9559),
    "Cuernavaca": (18.9186, -99.2381),
    "Chihuahua": (28.6353, -106.2688),
    "Culiacán": (24.8136, -107.3937),
    "Durango": (24.0277, -104.6532),
    "Saltillo": (25.4267, -101.0081),
    "San Luis Potosí": (22.1505, -100.9789),
    "Aguascalientes": (21.8853, -102.2917),
    "Torreón": (25.5428, -103.4181),
}


def _empty_figure() -> go.Figure:
    """Return empty plotly figure when plotly is unavailable."""
    if HAS_PLOTLY:
        return go.Figure()
    return go.Figure()  # type: ignore


def _export_png_worker(spec: str, width: int, height: int, conn: Any) -> None:
    """Render a figure spec to PNG bytes in a child process."""
    try:
        import plotly.io as pio

        conn.send(pio.from_json(spec).to_image(format="png", width=width, height=height))
    except BaseException:  # noqa: BLE001 - the parent only needs "no image"
        conn.send(None)
    finally:
        conn.close()


def figure_to_base64_png(
    fig: go.Figure,
    width: int = 1000,
    height: int = 600,
    timeout_seconds: float = CHART_EXPORT_TIMEOUT_SECONDS,
) -> str:
    """Convert Plotly figure to base64-encoded PNG string for HTML embedding.

    Kaleido drives a headless Chrome to rasterize. When no browser is installed
    it blocks forever instead of raising, which would stall the whole report
    pipeline, so the export runs in a child process we can actually kill.
    Any failure degrades to an empty string and the report renders without the
    image.
    """
    if not HAS_PLOTLY or fig is None or _export_backend_wedged:
        return ""

    receiver, sender = multiprocessing.Pipe(duplex=False)
    process = multiprocessing.Process(
        target=_export_png_worker,
        args=(fig.to_json(), width, height, sender),
        daemon=True,
    )
    img_bytes: bytes | None = None
    try:
        process.start()
        sender.close()  # only the child holds the write end now, so poll sees EOF
        if receiver.poll(timeout_seconds):
            img_bytes = receiver.recv()
        else:
            # A timeout means the browser is missing or wedged for the whole
            # process, not for this one figure. A report renders 8 charts per
            # locale, so retrying each would cost 8 x timeout per locale.
            _mark_export_backend_wedged()
    except Exception:
        img_bytes = None
    finally:
        receiver.close()
        if process.is_alive():
            process.terminate()
        process.join(timeout=5)

    if not img_bytes:
        return ""
    return f"data:image/png;base64,{base64.b64encode(img_bytes).decode('utf-8')}"


def create_top_cities_chart(metrics: ReportMetrics, locale: str = "en") -> go.Figure:
    """Bar chart: top 10 cities by job count."""
    if not HAS_PLOTLY:
        return _empty_figure()

    top_n = min(10, len(metrics.city_counts))
    cities = metrics.city_counts[:top_n]

    labels = [item.label for item in cities]
    values = [item.count for item in cities]

    fig = go.Figure(
        data=[
            go.Bar(
                x=labels,
                y=values,
                marker_color="rgba(99, 110, 250, 0.8)",
                text=values,
                textposition="outside",
                hovertemplate="<b>%{x}</b><br>Jobs: %{y}<extra></extra>",
            )
        ]
    )

    title = "Top 10 Cities" if locale == "en" else "Top 10 Ciudades"
    fig.update_layout(
        title=title,
        xaxis_title="City" if locale == "en" else "Ciudad",
        yaxis_title="Job Count" if locale == "en" else "Conteo de Empleos",
        template="plotly_white",
        height=500,
        showlegend=False,
        hovermode="x unified",
    )
    fig.update_xaxes(tickangle=-45)
    return fig


def create_seniority_distribution_chart(metrics: ReportMetrics, locale: str = "en") -> go.Figure:
    """Pie chart: job distribution by seniority level."""
    seniority = metrics.seniority_counts

    labels = [item.label for item in seniority]
    values = [item.count for item in seniority]

    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=values,
                hovertemplate="<b>%{label}</b><br>Jobs: %{value} (%{percent})<extra></extra>",
                marker=dict(
                    colors=[
                        "rgba(99, 110, 250, 0.9)",
                        "rgba(239, 85, 59, 0.9)",
                        "rgba(0, 204, 150, 0.9)",
                        "rgba(171, 99, 250, 0.9)",
                        "rgba(255, 161, 90, 0.9)",
                    ]
                ),
            )
        ]
    )

    title = "Seniority Distribution" if locale == "en" else "Distribución de Antigüedad"
    fig.update_layout(
        title=title,
        template="plotly_white",
        height=500,
    )
    return fig


def create_remote_distribution_chart(metrics: ReportMetrics, locale: str = "en") -> go.Figure:
    """Pie chart: job distribution by remote type."""
    remote = metrics.remote_type_counts

    labels = [item.label for item in remote]
    values = [item.count for item in remote]

    fig = go.Figure(
        data=[
            go.Pie(
                labels=labels,
                values=values,
                hovertemplate="<b>%{label}</b><br>Jobs: %{value} (%{percent})<extra></extra>",
                marker=dict(
                    colors=[
                        "rgba(99, 110, 250, 0.9)",
                        "rgba(239, 85, 59, 0.9)",
                        "rgba(0, 204, 150, 0.9)",
                    ]
                ),
            )
        ]
    )

    title = "Remote vs On-site" if locale == "en" else "Remoto vs Presencial"
    fig.update_layout(
        title=title,
        template="plotly_white",
        height=500,
    )
    return fig


def create_top_tech_stack_chart(metrics: ReportMetrics, locale: str = "en") -> go.Figure:
    """Bar chart: top technologies/skills mentioned."""
    if not HAS_PLOTLY:
        return _empty_figure()

    tech = metrics.tech_stack_counts
    top_n = min(12, len(tech))
    top_tech = tech[:top_n]

    labels = [item.label for item in top_tech]
    values = [item.count for item in top_tech]

    fig = go.Figure(
        data=[
            go.Bar(
                y=labels,
                x=values,
                orientation="h",
                marker_color="rgba(0, 204, 150, 0.8)",
                text=values,
                textposition="outside",
                hovertemplate="<b>%{y}</b><br>Jobs: %{x}<extra></extra>",
            )
        ]
    )

    title = "Top 12 Technologies" if locale == "en" else "Top 12 Tecnologías"
    fig.update_layout(
        title=title,
        xaxis_title="Job Mentions" if locale == "en" else "Menciones en Empleos",
        yaxis_title="Technology" if locale == "en" else "Tecnología",
        template="plotly_white",
        height=550,
        showlegend=False,
        hovermode="y unified",
    )
    return fig


def create_employment_type_chart(metrics: ReportMetrics, locale: str = "en") -> go.Figure:
    """Bar chart: employment type distribution."""
    if not HAS_PLOTLY:
        return _empty_figure()

    employment = metrics.employment_type_counts

    labels = [item.label for item in employment]
    values = [item.count for item in employment]

    fig = go.Figure(
        data=[
            go.Bar(
                x=labels,
                y=values,
                marker_color="rgba(171, 99, 250, 0.8)",
                text=values,
                textposition="outside",
                hovertemplate="<b>%{x}</b><br>Jobs: %{y}<extra></extra>",
            )
        ]
    )

    title = "Employment Type" if locale == "en" else "Tipo de Empleador"
    fig.update_layout(
        title=title,
        xaxis_title="Employment Type" if locale == "en" else "Tipo de Empleador",
        yaxis_title="Job Count" if locale == "en" else "Conteo de Empleos",
        template="plotly_white",
        height=500,
        showlegend=False,
        hovermode="x unified",
    )
    fig.update_xaxes(tickangle=-45)
    return fig


def create_top_companies_chart(metrics: ReportMetrics, locale: str = "en") -> go.Figure:
    """Horizontal bar chart: top hiring companies."""
    if not HAS_PLOTLY:
        return _empty_figure()

    companies = metrics.top_company_counts
    top_n = min(10, len(companies))
    top_companies = companies[:top_n]

    labels = [item.label for item in top_companies]
    values = [item.count for item in top_companies]

    fig = go.Figure(
        data=[
            go.Bar(
                y=labels,
                x=values,
                orientation="h",
                marker_color="rgba(239, 85, 59, 0.8)",
                text=values,
                textposition="outside",
                hovertemplate="<b>%{y}</b><br>Openings: %{x}<extra></extra>",
            )
        ]
    )

    title = "Top 10 Hiring Companies" if locale == "en" else "Top 10 Empresas Contratando"
    fig.update_layout(
        title=title,
        xaxis_title="Job Openings" if locale == "en" else "Vacantes",
        yaxis_title="Company" if locale == "en" else "Empresa",
        template="plotly_white",
        height=500,
        showlegend=False,
        hovermode="y unified",
    )
    return fig


def create_industry_distribution_chart(metrics: ReportMetrics, locale: str = "en") -> go.Figure:
    """Horizontal bar chart: top industries."""
    if not HAS_PLOTLY:
        return _empty_figure()

    industries = metrics.industry_counts
    top_n = min(10, len(industries))
    top_industries = industries[:top_n]

    labels = [item.label for item in top_industries]
    values = [item.count for item in top_industries]

    fig = go.Figure(
        data=[
            go.Bar(
                y=labels,
                x=values,
                orientation="h",
                marker_color="rgba(255, 161, 90, 0.8)",
                text=values,
                textposition="outside",
                hovertemplate="<b>%{y}</b><br>Jobs: %{x}<extra></extra>",
            )
        ]
    )

    title = "Top 10 Industries" if locale == "en" else "Top 10 Industrias"
    fig.update_layout(
        title=title,
        xaxis_title="Job Count" if locale == "en" else "Conteo de Empleos",
        yaxis_title="Industry" if locale == "en" else "Industria",
        template="plotly_white",
        height=500,
        showlegend=False,
        hovermode="y unified",
    )
    return fig


def create_seniority_skills_heatmap(metrics: ReportMetrics, locale: str = "en") -> go.Figure:
    """Summary heatmap showing skill relevance across seniority levels.

    This is a stylized heatmap showing how many jobs at each seniority level
    mention top technologies.
    """
    if not HAS_PLOTLY:
        return _empty_figure()

    # For this version, we'll create a simple matrix showing distribution
    # This is a placeholder that shows top 8 tech x 5 seniority combos
    fig = go.Figure()

    title = (
        "Technology Alignment (Skill Popularity)" if locale == "en" else "Alineación Tecnológica"
    )
    fig.update_layout(
        title=title,
        template="plotly_white",
        height=400,
        annotations=[
            dict(
                text="No seniority data available",
                xref="paper",
                yref="paper",
                x=0.5,
                y=0.5,
                showarrow=False,
                font=dict(size=14, color="#999"),
            )
        ],
    )
    return fig


def create_jobs_distribution_map(metrics: ReportMetrics, locale: str = "en") -> str:
    """Create interactive folium map showing job distribution by city.

    Returns HTML string that can be embedded directly in reports.
    """
    try:
        import folium
    except ImportError:
        return ""  # Folium not installed, return empty

    # Mexico center coordinates
    mexico_center = [23.0, -102.0]

    # Create base map with CartoDB tileset (lighter than default)
    map_obj = folium.Map(
        location=mexico_center,
        zoom_start=5,
        tiles="CartoDB positron",
        prefer_canvas=True,
    )

    # Get top cities and add circle markers
    top_cities = metrics.city_counts[:10]
    max_count = max((c.count for c in top_cities), default=1)

    for city_data in top_cities:
        if city_data.label in _CITY_COORDINATES:
            lat, lon = _CITY_COORDINATES[city_data.label]

            # Radius based on job count (scaled 5-25px)
            radius = 5 + (city_data.count / max_count) * 20

            # Color intensity based on job count
            intensity = min(255, int((city_data.count / max_count) * 255))
            color = f"#{intensity:02x}63c0"  # Purple-ish gradient

            # Add marker with city info
            popup_text = f"<b>{city_data.label}</b><br>Jobs: {city_data.count}"
            if locale == "es":
                popup_text = f"<b>{city_data.label}</b><br>Empleos: {city_data.count}"

            folium.CircleMarker(
                location=[lat, lon],
                radius=radius,
                popup=folium.Popup(popup_text, max_width=200),
                color=color,
                fill=True,
                fillColor=color,
                fillOpacity=0.7,
                weight=2,
            ).add_to(map_obj)

    # Convert to HTML string (self-contained with all CSS/JS)
    try:
        html_output = map_obj._repr_html_()
        if isinstance(html_output, bytes):
            return html_output.decode("utf-8")
        return html_output
    except Exception:
        return ""


def create_tech_stack_overview_heatmap(metrics: ReportMetrics, locale: str = "en") -> go.Figure:
    """Create interactive Plotly heatmap showing tech stack prominence.

    Shows top technologies with job count and normalized frequency.
    """
    if not HAS_PLOTLY:
        return _empty_figure()

    tech_data = metrics.tech_stack_counts[:12]  # Top 12 technologies

    if not tech_data:
        fig = go.Figure()
        fig.add_annotation(text="No technology data available", showarrow=False)
        return fig

    labels = [item.label for item in tech_data]
    values = [item.count for item in tech_data]
    max_val = max(values)
    normalized = [v / max_val * 100 for v in values]

    # Create heatmap as horizontal bars with color intensity
    fig = go.Figure(
        data=[
            go.Bar(
                y=labels,
                x=values,
                orientation="h",
                marker=dict(
                    color=normalized,
                    colorscale="Viridis",
                    showscale=True,
                    colorbar=dict(title="Frequency %", tickformat=".0f"),
                ),
                text=values,
                textposition="outside",
                hovertemplate="<b>%{y}</b><br>Jobs: %{x}<extra></extra>",
            )
        ]
    )

    title = "Technology Stack Overview" if locale == "en" else "Resumen de Stack Tecnológico"
    fig.update_layout(
        title=title,
        xaxis_title="Job Mentions" if locale == "en" else "Menciones en Empleos",
        yaxis_title="Technology" if locale == "en" else "Tecnología",
        template="plotly_white",
        height=500,
        showlegend=False,
        hovermode="y",
    )
    fig.update_yaxes(autorange="reversed")
    return fig


def create_word_cloud_text(metrics: ReportMetrics) -> str:
    """Generate word cloud visualization for tech stack.

    Returns HTML-embeddable PNG as base64 data URI.
    """
    try:
        import matplotlib.pyplot as plt
        from wordcloud import WordCloud
    except ImportError:
        return ""

    # Build word frequency dictionary from tech stack
    tech_data = metrics.tech_stack_counts
    if not tech_data:
        return ""

    word_freq = {item.label: item.count for item in tech_data}

    # Create word cloud with project's color scheme
    wordcloud = WordCloud(
        width=1000,
        height=600,
        background_color="white",
        colormap="cool",
        relative_scaling=0.5,
        min_font_size=12,
        max_words=50,
        prefer_horizontal=0.7,
        collocations=False,
    ).generate_from_frequencies(word_freq)

    # Render to matplotlib figure
    fig, ax = plt.subplots(figsize=(12, 7), dpi=100)
    ax.imshow(wordcloud, interpolation="bilinear")
    ax.axis("off")
    fig.tight_layout(pad=0)

    # Convert to base64 PNG
    buf = BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", facecolor="white")
    buf.seek(0)
    img_bytes = buf.read()
    buf.close()
    plt.close(fig)

    b64 = base64.b64encode(img_bytes).decode("utf-8")
    return f"data:image/png;base64,{b64}"


# Fixed bucket order matches metrics._experience_bucket's own label set, so every
# title's bars land on the same x-axis slots even when a bucket is absent for one title.
_EXPERIENCE_BUCKET_ORDER = ("0-1 years", "2-3 years", "4-5 years", "6+ years", "Unknown")

_TITLE_COMPARISON_COLORS = (
    "rgba(99, 110, 250, 0.85)",
    "rgba(239, 85, 59, 0.85)",
    "rgba(0, 204, 150, 0.85)",
    "rgba(171, 99, 250, 0.85)",
    "rgba(255, 161, 90, 0.85)",
)


def _dimension_share(counts: tuple[Any, ...], label: str, denominator: int) -> float:
    """Return one label's share of denominator as a percentage, 0 when nothing to divide."""
    if denominator <= 0:
        return 0.0
    count = next((item.count for item in counts if item.label == label), 0)
    return round(count / denominator * 100, 1)


def _top_shared_tech_labels(
    title_metrics: tuple[tuple[str, ReportMetrics], ...], top_n: int = 5
) -> list[str]:
    """Rank tech-stack labels by total mentions across all titles, for one shared x-axis."""
    totals: dict[str, int] = {}
    for _title, metrics in title_metrics:
        for item in metrics.tech_stack_counts:
            totals[item.label] = totals.get(item.label, 0) + item.count
    ranked = sorted(totals.items(), key=lambda pair: (-pair[1], pair[0].casefold()))
    return [label for label, _count in ranked[:top_n]]


def create_cross_title_comparison_chart(
    title_metrics: tuple[tuple[str, ReportMetrics], ...],
    locale: str = "en",
) -> go.Figure:
    """Compare search titles side by side on tech stack, English requirement, and
    experience bucket mix, each as a share of that title's own job count.

    Shares rather than raw counts, so a title with a fraction of another title's job
    count (collection loss differs per title) is still comparable on the same axis.
    Returns an empty figure for fewer than two titles, matching the threshold
    build_title_report_metrics already applies before this is ever called.
    """
    if not HAS_PLOTLY or len(title_metrics) < 2:
        return _empty_figure()

    from plotly.subplots import make_subplots

    tech_title = "Top Tech Stack Share" if locale == "en" else "Participación de Stack Tecnológico"
    english_title = (
        "English Required Share" if locale == "en" else "Participación de Inglés Requerido"
    )
    experience_title = (
        "Experience Bucket Mix" if locale == "en" else "Mezcla de Rangos de Experiencia"
    )

    fig = make_subplots(
        rows=1,
        cols=3,
        subplot_titles=(tech_title, english_title, experience_title),
    )

    top_tech_labels = _top_shared_tech_labels(title_metrics)
    bucket_labels = list(_EXPERIENCE_BUCKET_ORDER)

    for index, (title, metrics) in enumerate(title_metrics):
        color = _TITLE_COMPARISON_COLORS[index % len(_TITLE_COMPARISON_COLORS)]

        tech_shares = [
            _dimension_share(metrics.tech_stack_counts, label, metrics.job_count)
            for label in top_tech_labels
        ]
        fig.add_trace(
            go.Bar(
                name=title,
                x=top_tech_labels,
                y=tech_shares,
                marker_color=color,
                legendgroup=title,
            ),
            row=1,
            col=1,
        )

        english_share = _dimension_share(
            metrics.english_requirement_counts, "Required", metrics.job_count
        )
        fig.add_trace(
            go.Bar(
                name=title,
                x=["Required"],
                y=[english_share],
                marker_color=color,
                legendgroup=title,
                showlegend=False,
            ),
            row=1,
            col=2,
        )

        bucket_shares = [
            _dimension_share(metrics.experience_bucket_counts, label, metrics.job_count)
            for label in bucket_labels
        ]
        fig.add_trace(
            go.Bar(
                name=title,
                x=bucket_labels,
                y=bucket_shares,
                marker_color=color,
                legendgroup=title,
                showlegend=False,
            ),
            row=1,
            col=3,
        )

    y_title = "% of title's jobs" if locale == "en" else "% de vacantes del título"
    fig.update_yaxes(title_text=y_title, row=1, col=1)
    fig.update_layout(
        barmode="group",
        template="plotly_white",
        height=500,
    )
    return fig


def create_all_charts(metrics: ReportMetrics, locale: str = "en") -> dict[str, go.Figure]:
    """Generate all report charts."""
    return {
        "top_cities": create_top_cities_chart(metrics, locale),
        "seniority_dist": create_seniority_distribution_chart(metrics, locale),
        "remote_dist": create_remote_distribution_chart(metrics, locale),
        "tech_stack": create_top_tech_stack_chart(metrics, locale),
        "employment": create_employment_type_chart(metrics, locale),
        "companies": create_top_companies_chart(metrics, locale),
        "industries": create_industry_distribution_chart(metrics, locale),
        "tech_heatmap": create_tech_stack_overview_heatmap(metrics, locale),
    }
