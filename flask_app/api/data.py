"""
Data API blueprint: JSON endpoints consumed by Plotly.js on the client side.
"""
from functools import lru_cache
from hashlib import sha256

import pandas as pd
import plotly.express as px
from flask import Blueprint, current_app, jsonify, request

from flask_app.theme import (
    FONT_MONO,
    INK_1,
    INK_3,
    INK_4,
    PLOTLY_OPTS,
    RULE_STRONG,
    SEQUENTIAL,
    SURFACE_3,
)
from flask_app.utils.data_loader import (
    EVENT_COLORS,
    load_main_data,
    load_monthly_by_country,
    load_monthly_by_type,
    load_monthly_total,
)

data_bp = Blueprint("data", __name__)


def _records(df: pd.DataFrame):
    # Pandas converts missing/non-finite values to null, which is valid JSON.
    return current_app.response_class(
        df.to_json(orient="records", date_format="iso"), mimetype="application/json"
    )

# ── Données JSON ──────────────────────────────────────────────────────────────

@data_bp.route("/data/summary")
def summary():
    df = load_main_data()
    return jsonify({
        "total_incidents": int(df.shape[0]),
        "total_fatalities": int(df["fatalities"].sum()),
        "countries": df["country"].unique().tolist(),
        "date_range": {
            "start": str(df["event_date"].min().date()),
            "end":   str(df["event_date"].max().date()),
        },
    })


@data_bp.route("/data/monthly")
def monthly():
    country = request.args.get("country")
    df = load_monthly_by_country()
    if country:
        df = df[df["country"] == country]
    return _records(df.drop(columns=["year_month_dt"]))


@data_bp.route("/data/monthly-type")
def monthly_type():
    df = load_monthly_by_type()
    return _records(df.drop(columns=["year_month_dt"]))


@data_bp.route("/data/monthly-total")
def monthly_total():
    df = load_monthly_total()
    return _records(df.drop(columns=["year_month_dt"]))


# ── Données carte (JSON compact, chargé une seule fois) ──────────────────────

@lru_cache(maxsize=1)
def _map_payload() -> tuple[bytes, str]:
    """Serialize the process's dataset once. Keep mutable response headers per request."""
    df = load_main_data()
    out = pd.DataFrame({
        "la": df["latitude"].round(4),
        "lo": df["longitude"].round(4),
        "et": df["event_type"],
        "fa": df["fatalities"].astype(int),
        "yr": df["year"].astype(int),
        "dt": df["event_date"].astype(str).str[:10],
        "co": df["country"],
        "r":  df["admin1"],
        "lc": df["location"],
        "ac": df["actor1"],
    })
    payload = out.to_json(orient="records", date_format="iso").encode("utf-8")
    return payload, sha256(payload).hexdigest()


@data_bp.route("/data/map-points")
def map_points():
    payload, etag = _map_payload()
    response = current_app.response_class(payload, mimetype="application/json")
    # The same data may be served with different content encodings by Flask-Compress.
    response.set_etag(etag, weak=True)
    response.cache_control.no_cache = True
    return response.make_conditional(request)


# ── Carte Plotly (WebGL, supporte 23 000+ points sans lag) ───────────────────

_HOVERLABEL = dict(
    bgcolor=SURFACE_3,
    bordercolor=RULE_STRONG,
    font=dict(family=FONT_MONO, size=11, color=INK_1),
    align="left",
)


def _build_scatter_map(df: pd.DataFrame) -> str:
    df = df.copy()
    df["size"]       = (df["fatalities"] * 0.4 + 5).clip(5, 22)
    df["date_str"]   = df["event_date"].astype(str).str[:10]
    df["fatalities"] = df["fatalities"].astype(int)

    fig = px.scatter_map(
        df,
        lat="latitude", lon="longitude",
        color="event_type",
        color_discrete_map=EVENT_COLORS,
        size="size",
        size_max=22,
        hover_name="event_type",
        hover_data={
            "date_str":   True,
            "country":    True,
            "admin1":     True,
            "location":   True,
            "actor1":     True,
            "fatalities": True,
            "size":       False,
            "latitude":   False,
            "longitude":  False,
        },
        labels={
            "date_str":   "Date",
            "admin1":     "Region",
            "actor1":     "Actor",
            "fatalities": "Fatalities",
        },
        map_style="open-street-map",
        center={"lat": 15.0, "lon": -2.0},
        zoom=5,
        opacity=0.72,
    )
    fig.update_layout(
        height=600,
        margin={"r": 0, "t": 0, "l": 0, "b": 48},
        paper_bgcolor="rgba(0,0,0,0)",
        hoverlabel=_HOVERLABEL,
        legend=dict(
            bgcolor="rgba(0,0,0,0)",
            borderwidth=0,
            font=dict(family=FONT_MONO, size=10, color=INK_3),
            title=dict(text=""),
            orientation="h",
            yanchor="top",
            y=-0.02,
            xanchor="left",
            x=0,
        ),
    )
    return fig.to_html(**PLOTLY_OPTS)


def _build_density_map(df: pd.DataFrame) -> str:
    df = df.copy()
    df["weight"] = (df["fatalities"].clip(lower=1))

    fig = px.density_map(
        df,
        lat="latitude", lon="longitude",
        z="weight",
        radius=14,
        map_style="open-street-map",
        center={"lat": 15.0, "lon": -2.0},
        zoom=5,
        color_continuous_scale=SEQUENTIAL,
    )
    fig.update_layout(
        height=600,
        margin={"r": 0, "t": 0, "l": 0, "b": 0},
        paper_bgcolor="rgba(0,0,0,0)",
        hoverlabel=_HOVERLABEL,
        coloraxis_colorbar=dict(
            title=dict(text="intensity",
                       font=dict(family=FONT_MONO, size=10, color=INK_4)),
            tickfont=dict(family=FONT_MONO, size=10, color=INK_3),
            outlinewidth=0,
            thickness=8,
            len=0.6,
        ),
    )
    return fig.to_html(**PLOTLY_OPTS)


@data_bp.route("/map/chart")
def map_chart():
    """Retourne le HTML Plotly de la carte, injecté directement dans la page."""
    df = load_main_data().copy()

    countries = request.args.getlist("countries") or df["country"].unique().tolist()
    try:
        year_start = int(request.args.get("year_start", int(df["year"].min())))
        year_end = int(request.args.get("year_end", int(df["year"].max())))
    except (TypeError, ValueError):
        return jsonify({"error": "Years must be integers."}), 400
    if not 1 <= year_start <= year_end <= 9999:
        return jsonify({"error": "Invalid year range."}), 400
    if not set(countries).issubset(set(df["country"].unique())):
        return jsonify({"error": "Unknown country."}), 400
    map_type   = request.args.get("map_type", "incidents")
    if map_type not in {"incidents", "heatmap"}:
        return jsonify({"error": "Map type must be 'incidents' or 'heatmap'."}), 400

    df_f = df[
        df["country"].isin(countries) &
        df["year"].between(year_start, year_end)
    ].copy()

    if df_f.empty:
        return (
            "<p style='color:var(--ink-3);padding:var(--sp-6);"
            "font-family:var(--font-mono);font-size:0.6875rem;'>"
            "no data for the selected filters</p>"
        )

    chart_html = (
        _build_scatter_map(df_f) if map_type == "incidents"
        else _build_density_map(df_f)
    )
    return chart_html
