import pytest

from flask_app.chat import rag


@pytest.mark.parametrize(("question", "expected"), [
    ("How many people died in Mali?", []),
    ("A period of conflict and violence?", []),
    ("IED attacks?", ["Explosions/Remote violence"]),
    ("Violence against civilians?", ["Violence against civilians"]),
    ("Manifestations au Mali?", ["Protests"]),
    ("Émeutes au Niger?", ["Riots"]),
    ("Combats au Burkina?", ["Battles"]),
])
def test_event_detection_matches_words_and_french(question, expected):
    assert rag.detect_intent(question)["event_types"] == expected


@pytest.mark.parametrize(("question", "years"), [
    ("between 2020 and 2023", [2020, 2021, 2022, 2023]),
    ("entre 2020 et 2023", [2020, 2021, 2022, 2023]),
    ("de 2020 à 2023", [2020, 2021, 2022, 2023]),
    ("2020–2023", [2020, 2021, 2022, 2023]),
    ("compare 2020 and 2023", [2020, 2023]),
    ("in 2030", [2030]),
])
def test_years_and_ranges(question, years):
    assert rag.detect_intent(question)["years"] == years


def test_country_names_do_not_match_inside_other_words():
    assert rag.detect_intent("Nigeria and Somalia")["countries"] == []
    assert rag.detect_intent("Burkina and Niger")["countries"] == ["Niger", "Burkina Faso"]


def test_empty_event_results_do_not_fall_back_to_all_events(monkeypatch, incidents):
    monkeypatch.setattr(rag, "load_main_data", lambda: incidents)
    context = rag.retrieve(rag.detect_intent("Protests in Niger in 2023"))
    assert context["total_incidents"] == 0
    assert context["total_fatalities"] == 0
    assert context["date_range"] == (None, None)
    assert context["by_country"] == []
    text = rag.build_prompt("Protests in Niger in 2023", context)[1]["content"]
    assert "No records match" in text
    assert "NaT" not in text


def test_year_outside_coverage_does_not_return_all_data(monkeypatch, incidents):
    monkeypatch.setattr(rag, "load_main_data", lambda: incidents)
    context = rag.retrieve(rag.detect_intent("Total incidents in 2030?"))
    assert context["total_incidents"] == 0
    assert context["coverage"] == ("2020-01-01", "2023-02-01")


def test_range_retrieves_intermediate_years(monkeypatch, incidents):
    monkeypatch.setattr(rag, "load_main_data", lambda: incidents)
    context = rag.retrieve(rag.detect_intent("Mali between 2020 and 2022"))
    assert context["total_incidents"] == 3
    assert context["total_fatalities"] == 6
    assert len(context["yearly_trend"]) == 3
