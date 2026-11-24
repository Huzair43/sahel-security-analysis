"""
Design system, Plotly side.

Source unique de vérité pour les couleurs de données et le rendu des figures.
Les valeurs sont le miroir exact des tokens CSS de static/css/main.css.

Usage dans une route :

    from flask_app.theme import PLOTLY_OPTS, finalize

    fig = px.bar(...)
    finalize(fig, height=340, pad="y")      # pad = axe portant les étiquettes
    html = fig.to_html(**PLOTLY_OPTS)
"""
import re

import plotly.graph_objects as go
import plotly.io as pio
from markupsafe import Markup


def deferred_chart(html: str) -> Markup:
    """Let the page paint before loading and rendering the Plotly bundle."""
    def defer_script(match):
        attributes = re.sub(r'\s+type\s*=\s*([\"\']).*?\1', '', match.group(1), flags=re.IGNORECASE)
        return f'<script type="application/sahel-chart"{attributes}>'

    return Markup(re.sub(r'<script\b([^>]*)>', defer_script, html, flags=re.IGNORECASE))

# ── Surfaces et encres (miroir des tokens CSS) ────────────────────────────────
BG        = "#F3F6FA"
SURFACE_1 = "#FFFFFF"
SURFACE_2 = "#F6F8FB"
SURFACE_3 = "#EDF2F7"

RULE_SUBTLE = "#E9EEF4"
RULE        = "#DCE4ED"
RULE_STRONG = "#B9C7D5"

INK_1 = "#192D40"
INK_2 = "#4E6378"
INK_3 = "#576C80"
INK_4 = "#5E7084"

# ── Couleur signal, réservée à l'interaction et au haut de l'échelle ──────────
SIGNAL = "#B24F38"

# ── Familles de police (fichiers locaux chargés par le CSS) ─────────────────
FONT_SANS = "IBM Plex Sans, system-ui, sans-serif"
FONT_MONO = "IBM Plex Mono, ui-monospace, monospace"

# ── Palette catégorielle, ordonnée par sévérité ──────────────────────────────
# Versant chaud : violence létale. Versant froid : troubles civils.
# Gris : catégorie résiduelle.
EVENT_COLORS = {
    "Violence against civilians": "#CE5E60",
    "Battles":                    "#CD8A4A",
    "Explosions/Remote violence": "#AD923D",
    "Protests":                   "#498D94",
    "Riots":                      "#8179B6",
    "Strategic developments":     "#8190A0",
}

COUNTRY_COLORS = {
    "Burkina Faso": "#C76A50",
    "Mali":         "#B58A32",
    "Niger":        "#4589A7",
}

# Ordre d'affichage stable, du plus létal au résiduel.
EVENT_ORDER = list(EVENT_COLORS.keys())

# ── Échelle séquentielle, monochrome ancrée sur la couleur signal ────────────
SEQUENTIAL = [
    [0.00, "#F4E2D3"],
    [0.20, "#E7BCA0"],
    [0.40, "#D59575"],
    [0.60, "#C26A55"],
    [0.80, "#AE4E49"],
    [1.00, "#8C393E"],
]

# Version plate, pour le JS de la carte et les color_continuous_scale.
SEQUENTIAL_FLAT = [c for _, c in SEQUENTIAL]

COLORWAY = list(EVENT_COLORS.values())

TEMPLATE_NAME = "sahel"


def _axis(mono: bool = False) -> dict:
    """Axe commun. `mono` pour les axes numériques (chiffres tabulaires)."""
    return dict(
        gridcolor=RULE_SUBTLE,
        griddash="dot",
        zerolinecolor=RULE,
        linecolor=RULE,
        showline=True,
        ticks="outside",
        ticklen=4,
        tickcolor=RULE,
        tickfont=dict(
            family=FONT_MONO if mono else FONT_SANS,
            size=12,
            color=INK_3,
        ),
        title=dict(
            font=dict(family=FONT_MONO, size=12, color=INK_4),
            standoff=12,
        ),
        automargin=True,
    )


def register() -> None:
    """Enregistre le template Plotly global et en fait le défaut."""
    pio.templates[TEMPLATE_NAME] = go.layout.Template(
        layout=go.Layout(
            font=dict(family=FONT_SANS, size=13, color=INK_2),
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            colorway=COLORWAY,
            colorscale=dict(sequential=SEQUENTIAL, sequentialminus=SEQUENTIAL),
            xaxis=_axis(mono=False),
            yaxis=_axis(mono=True),
            margin=dict(l=8, r=16, t=16, b=8),
            hoverlabel=dict(
                bgcolor=SURFACE_3,
                bordercolor=RULE_STRONG,
                font=dict(family=FONT_MONO, size=12, color=INK_1),
                align="left",
            ),
            hovermode="closest",
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.02,
                xanchor="left",
                x=0,
                bgcolor="rgba(0,0,0,0)",
                borderwidth=0,
                font=dict(family=FONT_SANS, size=13, color=INK_2),
                title=dict(text=""),
                itemsizing="constant",
            ),
            title=dict(text=""),
            separators=".,",   # 10,086 comme dans les cartes de métriques
            bargap=0.32,
            barcornerradius=5,
            coloraxis=dict(
                colorbar=dict(
                    outlinewidth=0,
                    thickness=8,
                    len=0.7,
                    tickfont=dict(family=FONT_MONO, size=12, color=INK_3),
                    title=dict(font=dict(family=FONT_MONO, size=12, color=INK_4)),
                )
            ),
        )
    )
    pio.templates.default = TEMPLATE_NAME


# ── Options d'export ─────────────────────────────────────────────────────────
# Plotly.js est déjà chargé dans base.html, on ne le réinjecte pas.
PLOTLY_OPTS = dict(
    full_html=False,
    include_plotlyjs=False,
    config={
        "responsive": True,
        "displaylogo": False,
        "modeBarButtonsToRemove": [
            "lasso2d", "select2d", "autoScale2d",
            "hoverClosestCartesian", "hoverCompareCartesian",
            "toggleSpikelines",
        ],
        "toImageButtonOptions": {"filename": "sahel-security-analysis", "scale": 2},
    },
)


def _numeric_values(fig, axis: str):
    """Toutes les valeurs numériques portées par `axis` sur l'ensemble des traces."""
    out = []
    for trace in fig.data:
        values = getattr(trace, axis, None)
        if values is None:
            continue
        for v in values:
            try:
                out.append(float(v))
            except (TypeError, ValueError):
                continue
    return out


def pad_axis(fig, axis: str = "y", pct: float = 0.15) -> None:
    """
    Étend la plage de `axis` de `pct` au-dessus du maximum.

    Sans cela, les étiquettes de valeur placées en `textposition="outside"`
    sont dessinées en espace pixel et se font tronquer par le cadre :
    l'autorange de Plotly ne réserve qu'environ 6 %.
    """
    values = _numeric_values(fig, axis)
    if not values:
        return

    top    = max(values)
    bottom = min(values)
    if top <= 0:
        return

    floor = 0 if bottom >= 0 else bottom * (1 + pct)
    fig.update_layout({f"{axis}axis": dict(range=[floor, top * (1 + pct)])})


def bar_categories(fig, axis: str = "y", size: int = 12) -> None:
    """
    Axe de catégories d'un graphique en barres : pas de grille, pas de ticks,
    police réduite. Sur un écran étroit, des libellés de catégorie trop larges
    écrasent la zone de tracé, c'est le principal risque de lisibilité.
    """
    fig.update_layout({
        f"{axis}axis": dict(
            showgrid=False,
            showline=False,
            ticks="",
            tickfont=dict(family=FONT_SANS, size=size, color=INK_2),
        )
    })


def hide_axis(fig, axis: str = "x") -> None:
    """Axe de valeur masqué quand chaque barre porte déjà son étiquette."""
    fig.update_layout({
        f"{axis}axis": dict(
            showticklabels=False, showgrid=False, showline=False, ticks="",
            title=dict(text=""),
        )
    })


def finalize(
    fig,
    *,
    height: int | None = None,
    pad: str | None = None,
    pad_pct: float = 0.15,
    margin: dict | None = None,
    legend: bool | None = None,
    hovermode: str | None = None,
):
    """
    Applique la finition commune à toutes les figures du site.

    height     hauteur en px (utiliser l'échelle 300 / 360 / 420 / 480)
    pad        axe à étendre quand la figure porte des étiquettes de valeur
    margin     surcharge des marges, par exemple pour loger des annotations
    legend     False pour masquer la légende
    hovermode  "x unified" sur les séries temporelles
    """
    layout: dict = {}

    if height is not None:
        layout["height"] = height
    if legend is not None:
        layout["showlegend"] = legend
    if hovermode is not None:
        layout["hovermode"] = hovermode
    if margin is not None:
        layout["margin"] = margin
    if layout:
        fig.update_layout(**layout)

    # Les étiquettes ne doivent jamais être rognées par la zone de tracé.
    fig.update_traces(
        selector=dict(type="bar"),
        cliponaxis=False,
        textfont=dict(family=FONT_MONO, size=13, color=INK_2),
    )
    fig.update_traces(
        selector=dict(type="scatter"),
        textfont=dict(family=FONT_MONO, size=12, color=INK_3),
    )

    if pad:
        pad_axis(fig, axis=pad, pct=pad_pct)

    return fig
