from pathlib import Path

import pandas as pd
import pytest

from flask_app.utils.data_loader import load_main_data

PROCESSED = Path(__file__).resolve().parents[1] / "data" / "processed"


def test_incidents_have_correct_iso_weeks():
    data = load_main_data()
    iso = data["event_date"].dt.isocalendar()
    expected = iso.year.astype(str) + "-W" + iso.week.astype(str).str.zfill(2)
    assert data["year_week"].eq(expected).all()


@pytest.mark.parametrize(("name", "keys"), [
    ("monthly_by_country", ["year_month", "country"]),
    ("monthly_by_type", ["year_month", "event_type"]),
    ("monthly_total", ["year_month"]),
])
def test_committed_aggregates_match_incidents(name, keys):
    data = load_main_data()
    saved = pd.read_csv(PROCESSED / f"{name}.csv")
    columns = [key for key in ("incidents", "fatalities") if key in saved.columns]
    actual = data.groupby(keys).agg(incidents=("event_id_cnty", "count"), fatalities=("fatalities", "sum")).reset_index()
    saved = saved.sort_values(keys).reset_index(drop=True)
    actual = actual.sort_values(keys).reset_index(drop=True)
    pd.testing.assert_frame_equal(saved[keys + columns], actual[keys + columns], check_dtype=False)
