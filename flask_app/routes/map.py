from flask import Blueprint, render_template

from flask_app.theme import (
    COUNTRY_COLORS,
    EVENT_COLORS,
    EVENT_ORDER,
    INK_1,
    INK_3,
    INK_4,
    SEQUENTIAL,
    SURFACE_3,
)
from flask_app.utils.data_loader import load_main_data
from flask_app.utils.views import view_filters

map_bp = Blueprint("map", __name__)


@map_bp.route("/map")
def map_view():
    df = load_main_data()
    _, year = view_filters(df)
    year_min, year_max = int(df["year"].min()), int(df["year"].max())

    # Les couleurs sont passées au JS depuis theme.py : une seule source de vérité.
    return render_template(
        "map.html",
        total_incidents=f"{len(df):,}",
        year_min=year_min,
        year_max=year_max,
        initial_year_min=year or year_min,
        initial_year_max=year or year_max,
        event_colors=EVENT_COLORS,
        # tojson trie les clés : l'ordre de sévérité doit être passé à part.
        event_order=EVENT_ORDER,
        country_colors={name: COUNTRY_COLORS.get(name, INK_3) for name in sorted(df["country"].unique())},
        map_theme={
            "ink1": INK_1,
            "ink3": INK_3,
            "ink4": INK_4,
            "surface3": SURFACE_3,
            "sequential": SEQUENTIAL,
        },
    )
