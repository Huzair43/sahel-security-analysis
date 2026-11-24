"""
RAG layer: Retrieval-Augmented Generation for the Sahel Security chatbot.

Backend-agnostic: extracts structured context from the ACLED DataFrame
based on the user's question, then formats a prompt for any LLM backend
(Gemma via Ollama or Llama via Groq).

Pipeline:
  1. detect_intent()  : identify countries, years, event types, actors
  2. retrieve()       : query the DataFrame, return stats as a dict
  3. build_prompt()   : assemble system prompt + context + user question
"""

import re
import unicodedata
from typing import Any

import pandas as pd

from flask_app.utils.data_loader import load_main_data

# ── Constants ──────────────────────────────────────────────────────────────────

COUNTRIES = ["Burkina Faso", "Mali", "Niger"]

EVENT_TYPES = [
    "Battles",
    "Violence against civilians",
    "Explosions/Remote violence",
    "Protests",
    "Riots",
    "Strategic developments",
]

SYSTEM_PROMPT = """You are a conflict data analyst specialized in the Sahel region \
(Burkina Faso, Mali, Niger). You answer questions using ACLED conflict data \
within the coverage dates provided in the context.

Rules:
- Be concise and factual. Use numbers from the context provided.
- If the context does not contain enough information to answer, say so clearly.
- Do not fabricate statistics. Only use what is in the context.
- Zero matching records outside the dataset's coverage does not mean no conflict occurred.
- Respect the requested filters; do not substitute other years or event types.
- Answer in the same language as the user's question.
- Format numbers with thousands separators (e.g. 1,842).
"""


# ── Intent detection ───────────────────────────────────────────────────────────

def detect_intent(question: str) -> dict[str, Any]:
    """
    Extract entities from the user's question.
    Returns a dict with keys: countries, years, event_types, keywords.
    """
    q = "".join(
        char for char in unicodedata.normalize("NFKD", question.casefold())
        if not unicodedata.combining(char)
    )

    # Countries
    countries = [c for c in COUNTRIES if re.search(rf"\b{re.escape(c.lower())}\b", q)]
    # Normalize common aliases
    if re.search(r"\bburkina\b", q) and "Burkina Faso" not in countries:
        countries.append("Burkina Faso")

    # Years
    years = {int(year) for year in re.findall(r"\b(?:18|19|20|21)\d{2}\b", q)}
    # Expand explicit intervals, while keeping "compare 2020 and 2023" discrete.
    year_pattern = r"((?:18|19|20|21)\d{2})"
    intervals = re.findall(
        rf"\b{year_pattern}\s*(?:-|–|—|to|through|until|a)\s*{year_pattern}\b", q
    )
    intervals += re.findall(
        rf"\b(?:between|entre)\s+{year_pattern}\s+(?:and|et)\s+{year_pattern}\b", q
    )
    for start, end in intervals:
        low, high = sorted((int(start), int(end)))
        years.update(range(low, high + 1))

    event_patterns = {
        "Battles": r"\b(?:battles?|batailles?|combats?|affrontements?)\b",
        "Violence against civilians": r"\b(?:civilians?|civils?)\b",
        "Explosions/Remote violence": r"\b(?:explosions?|remote\s+violence|ieds?|eei|bomb(?:s|ing|ings)?|explosifs?)\b",
        "Protests": r"\b(?:protests?|protesters?|manifestations?|manifestants?)\b",
        "Riots": r"\b(?:riots?|emeutes?)\b",
        "Strategic developments": r"\b(?:strategic\s+developments?|developpements?\s+strategiques?)\b",
    }
    event_types = [event for event, pattern in event_patterns.items() if re.search(pattern, q)]

    # General keywords
    keywords = {
        "fatalities": any(w in q for w in ["fatal", "dead", "death", "killed", "mort", "tué"]),
        "trend":      any(w in q for w in ["trend", "evolution", "increase", "decrease", "tendance", "évolution"]),
        "hotspot":    any(w in q for w in ["hotspot", "worst", "most affected", "zone", "region", "région"]),
        "actor":      any(w in q for w in ["actor", "group", "jnim", "iswap", "armed", "acteur", "groupe"]),
        "compare":    any(w in q for w in ["compar", "versus", "vs", "difference", "between"]),
        "summary":    any(w in q for w in ["summary", "overview", "total", "overall", "résumé", "général"]),
    }

    return {
        "countries":   countries,
        "years":       sorted(years),
        "event_types": event_types,
        "keywords":    keywords,
    }


# ── Data retrieval ─────────────────────────────────────────────────────────────

def retrieve(intent: dict[str, Any]) -> dict[str, Any]:
    """
    Query the ACLED DataFrame based on detected intent.
    Returns a structured dict of statistics used as RAG context.
    """
    df = load_main_data()

    # Apply filters
    mask = pd.Series(True, index=df.index)

    if intent["countries"]:
        mask &= df["country"].isin(intent["countries"])

    if intent["years"]:
        mask &= df["year"].isin(intent["years"])

    if intent["event_types"]:
        mask &= df["event_type"].isin(intent["event_types"])

    subset = df[mask]

    ctx: dict[str, Any] = {
        "total_incidents": len(subset),
        "total_fatalities": int(subset["fatalities"].sum()),
        "date_range": (
            str(subset["event_date"].min().date()) if not subset.empty else None,
            str(subset["event_date"].max().date()) if not subset.empty else None,
        ),
        "coverage": (
            str(df["event_date"].min().date()) if not df.empty else None,
            str(df["event_date"].max().date()) if not df.empty else None,
        ),
        "filters": {key: intent[key] for key in ("countries", "years", "event_types")},
    }

    # Breakdown by country
    ctx["by_country"] = (
        subset.groupby("country")
        .agg(incidents=("event_id_cnty", "count"), fatalities=("fatalities", "sum"))
        .rename_axis("country")
        .reset_index()
        .to_dict(orient="records")
    )

    # Breakdown by event type
    ctx["by_event_type"] = (
        subset.groupby("event_type")
        .agg(incidents=("event_id_cnty", "count"), fatalities=("fatalities", "sum"))
        .sort_values("incidents", ascending=False)
        .reset_index()
        .to_dict(orient="records")
    )

    # Top 5 regions
    ctx["top_regions"] = (
        subset.groupby(["country", "admin1"])
        .agg(incidents=("event_id_cnty", "count"), fatalities=("fatalities", "sum"))
        .sort_values("fatalities", ascending=False)
        .head(5)
        .reset_index()
        .to_dict(orient="records")
    )

    # Top 5 actors
    ctx["top_actors"] = (
        subset.groupby("actor1")
        .agg(incidents=("event_id_cnty", "count"))
        .sort_values("incidents", ascending=False)
        .head(5)
        .reset_index()
        .to_dict(orient="records")
    )

    # Yearly trend (only if not filtered on a single year)
    if not intent["years"] or len(intent["years"]) > 1:
        ctx["yearly_trend"] = (
            subset.groupby("year")
            .agg(incidents=("event_id_cnty", "count"), fatalities=("fatalities", "sum"))
            .reset_index()
            .to_dict(orient="records")
        )

    # Deadliest single incident
    if not subset.empty:
        worst = subset.nlargest(1, "fatalities").iloc[0]
        ctx["deadliest_incident"] = {
            "date":       str(worst["event_date"])[:10],
            "location":   worst.get("location", ""),
            "country":    worst.get("country", ""),
            "event_type": worst.get("event_type", ""),
            "actor":      worst.get("actor1", ""),
            "fatalities": int(worst["fatalities"]),
        }

    return ctx


# ── Prompt builder ─────────────────────────────────────────────────────────────

def _fmt(ctx: dict[str, Any]) -> str:
    """Format the retrieved context as readable text for the LLM."""
    lines = []

    lines.append(f"Total incidents: {ctx['total_incidents']:,}")
    lines.append(f"Total fatalities: {ctx['total_fatalities']:,}")
    if ctx["date_range"][0] is None:
        lines.append("No records match the requested filters.")
    else:
        lines.append(f"Date range: {ctx['date_range'][0]} to {ctx['date_range'][1]}")
    if ctx.get("coverage"):
        lines.append(f"Dataset coverage: {ctx['coverage'][0]} to {ctx['coverage'][1]}")
    for key, values in ctx.get("filters", {}).items():
        if values:
            lines.append(f"Requested {key}: {', '.join(map(str, values))}")

    if ctx.get("by_country"):
        lines.append("\nBreakdown by country:")
        for row in ctx["by_country"]:
            lines.append(
                f"  {row['country']}: {row['incidents']:,} incidents, "
                f"{int(row['fatalities']):,} fatalities"
            )

    if ctx.get("by_event_type"):
        lines.append("\nBreakdown by event type:")
        for row in ctx["by_event_type"]:
            lines.append(
                f"  {row['event_type']}: {row['incidents']:,} incidents, "
                f"{int(row['fatalities']):,} fatalities"
            )

    if ctx.get("top_regions"):
        lines.append("\nTop 5 most affected regions:")
        for row in ctx["top_regions"]:
            lines.append(
                f"  {row['admin1']} ({row['country']}): "
                f"{row['incidents']:,} incidents, {int(row['fatalities']):,} fatalities"
            )

    if ctx.get("top_actors"):
        lines.append("\nTop 5 most active primary actors:")
        for row in ctx["top_actors"]:
            lines.append(f"  {row['actor1']}: {row['incidents']:,} incidents")

    if ctx.get("yearly_trend"):
        lines.append("\nYearly trend:")
        for row in ctx["yearly_trend"]:
            lines.append(
                f"  {int(row['year'])}: {row['incidents']:,} incidents, "
                f"{int(row['fatalities']):,} fatalities"
            )

    if ctx.get("deadliest_incident"):
        d = ctx["deadliest_incident"]
        lines.append(
            f"\nDeadliest single incident: {d['date']} in {d['location']} "
            f"({d['country']}), {d['fatalities']:,} fatalities, "
            f"{d['event_type']} by {d['actor']}"
        )

    return "\n".join(lines)


def build_prompt(question: str, context: dict[str, Any]) -> list[dict[str, str]]:
    """
    Build the messages list for the LLM (OpenAI-compatible format).
    Returns: [{"role": "system", ...}, {"role": "user", ...}]
    """
    context_text = _fmt(context)

    user_message = (
        f"Context (ACLED data):\n{context_text}\n\n"
        f"Question: {question}"
    )

    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user",   "content": user_message},
    ]


# ── Main entry point ───────────────────────────────────────────────────────────

def get_rag_prompt(question: str) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """
    Full RAG pipeline: detect intent, retrieve data, build prompt.
    Returns (messages, context). Context is kept for logging/debugging.
    """
    intent  = detect_intent(question)
    context = retrieve(intent)
    messages = build_prompt(question, context)
    return messages, context
