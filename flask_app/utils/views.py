"""Shared view filters and presentation metadata for the dashboard."""

import pandas as pd
from flask import request, url_for
from werkzeug.exceptions import BadRequest

from flask_app.utils.data_loader import load_main_data

PAGES = {
    "main.index": ("Overview", "Dashboard", "The region at a glance"),
    "map.map_view": ("Conflict map", "Dashboard", "Explore the study area"),
    "trends.trends": ("Temporal trends", "Analysis", "Patterns over time"),
    "hotspots.hotspots": ("Conflict hotspots", "Analysis", "Places and actors"),
    "bayesian.bayesian": ("Bayesian analysis", "Research", "Conflict and inflation"),
    "about.about": ("About the project", "Research", "Sources and methodology"),
}
FILTERED_PAGES = {"main.index", "trends.trends", "hotspots.hotspots", "map.map_view"}


def filtered_data():
    """Apply the same country/year selection to all descriptive analyses."""
    df = load_main_data()
    country = request.args.get("country", "")
    year = request.args.get("year", "")
    if country:
        if country not in set(df["country"]):
            raise BadRequest("Choose a country from the study region.")
        df = df[df["country"] == country]
    if year:
        try:
            selected_year = int(year)
        except ValueError as exc:
            raise BadRequest("Choose a valid year.") from exc
        if selected_year not in set(load_main_data()["year"]):
            raise BadRequest("Choose a year within the dataset's coverage.")
        df = df[df["year"] == selected_year]
    return df


def monthly_views(df):
    frames = []
    for keys in (["year_month", "country"], ["year_month", "event_type"], ["year_month"]):
        frame = df.groupby(keys).agg(
            incidents=("event_id_cnty", "count"), fatalities=("fatalities", "sum")
        ).reset_index()
        frame["year_month_dt"] = pd.to_datetime(frame["year_month"])
        frames.append(frame)
    return tuple(frames)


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
