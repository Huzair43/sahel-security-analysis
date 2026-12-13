"""Shared view filters and presentation metadata for the dashboard."""

from flask import request, url_for
from werkzeug.exceptions import BadRequest

from flask_app.utils.data_loader import load_main_data
from src.analysis import monthly_counts

PAGES = {
    "main.index": ("Overview", "Dashboard", "The region at a glance"),
    "map.map_view": ("Conflict map", "Dashboard", "Explore the study area"),
    "trends.trends": ("Temporal trends", "Analysis", "Patterns over time"),
    "hotspots.hotspots": ("Conflict hotspots", "Analysis", "Places and actors"),
    "bayesian.bayesian": ("Bayesian analysis", "Research", "Conflict and inflation"),
    "about.about": ("About the project", "Research", "Sources and methodology"),
}
FILTERED_PAGES = {"main.index", "trends.trends", "hotspots.hotspots", "map.map_view"}


def view_filters(df):
    """Validate filters against the entire dataset, even when their intersection is empty."""
    country = request.args.get("country", "")
    year = request.args.get("year", "")
    if country and country not in df["country"].unique():
        raise BadRequest("Choose a country from the study region.")
    if year and year not in {str(value) for value in df["year"].unique()}:
        raise BadRequest("Choose a year within the dataset's coverage.")
    return country, int(year) if year else None


def filtered_data():
    """Apply the same country/year selection to all descriptive analyses."""
    df = load_main_data()
    country, year = view_filters(df)
    if country:
        df = df[df["country"] == country]
    if year is not None:
        df = df[df["year"] == year]
    return df


def monthly_views(df):
    return monthly_counts(df, "country"), monthly_counts(df, "event_type"), monthly_counts(df)


def presentation_context():
    df = load_main_data()
    title, section, description = PAGES.get(request.endpoint, ("Sahel Security Analysis", "Workspace", ""))
    start, end = df["event_date"].min(), df["event_date"].max()

    def view_url(endpoint):
        values = {}
        if endpoint in FILTERED_PAGES:
            values = {key: request.args[key] for key in ("country", "year") if request.args.get(key)}
        return url_for(endpoint, **values)

    return {
        "page_name": title,
        "page_section": section,
        "page_description": description,
        "view_url": view_url,
        "study_period": f"{start:%b %Y} – {end:%b %Y}",
        "study_date_range": f"{start:%d %b %Y} – {end:%d %b %Y}",
        "study_years": sorted(int(year) for year in df["year"].unique()),
        "study_countries": sorted(df["country"].unique()),
        "selected_country": request.args.get("country", ""),
        "selected_year": request.args.get("year", ""),
    }
