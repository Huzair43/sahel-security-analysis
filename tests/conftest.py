import pandas as pd
import pytest
import requests

from flask_app import create_app


@pytest.fixture(autouse=True)
def no_external_requests(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Tests must mock external HTTP requests.")

    monkeypatch.setattr(requests.sessions.Session, "request", blocked)


@pytest.fixture
def app(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    return create_app({"TESTING": True, "CHAT_BACKEND": "groq"})


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def incidents():
    rows = [
        ("A", "2020-01-01", "Mali", "Battles", 2),
        ("B", "2021-01-01", "Mali", "Protests", 0),
        ("C", "2022-01-01", "Mali", "Battles", 4),
        ("D", "2023-01-01", "Niger", "Explosions/Remote violence", 3),
        ("E", "2023-02-01", "Burkina Faso", "Violence against civilians", 5),
    ]
    df = pd.DataFrame(rows, columns=["event_id_cnty", "event_date", "country", "event_type", "fatalities"])
    df["event_date"] = pd.to_datetime(df["event_date"])
    df["year"] = df["event_date"].dt.year
    df["year_month"] = df["event_date"].dt.strftime("%Y-%m")
    df["admin1"] = "Region"
    df["location"] = "Town"
    df["actor1"] = "Actor"
    df["notes"] = "Test incident"
    df["latitude"] = 15.0
    df["longitude"] = -2.0
    return df
