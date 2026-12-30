import pytest

from backend.services.grading_engine import band_for_percent, compute_weighted_percent
from backend.services.template_mapping import guess_mapping


@pytest.mark.parametrize(
    "percent,expected",
    [
        (0, "E"), (34.99, "E"), (35, "D"), (49.99, "D"),
        (50, "C"), (64.99, "C"), (65, "B"), (79.99, "B"),
        (80, "A"), (100, "A"),
    ],
)
def test_grading_band_edges(db_session, world, percent, expected):
    band = band_for_percent(db_session, world["scheme"].id, percent)
    assert band is not None
    assert band.label == expected


def test_standalone_zero_weight_component_does_not_change_percent(db_session, world):
    scheme_id = world["scheme"].id
    baseline = compute_weighted_percent(db_session, scheme_id, {"CA": 70, "exam": 80})
    with_standalone = compute_weighted_percent(
        db_session,
        scheme_id,
        {"CA": 70, "exam": 80, "project_work": 0},
    )
    assert baseline == 78.0
    assert with_standalone == baseline


def test_known_template_headers_map_with_full_confidence():
    guessed = guess_mapping(["Candidate No", "Name"])
    assert guessed["Candidate No"]["field"] == "uneb_index_number"
    assert guessed["Candidate No"]["confidence"] == 1.0
    assert guessed["Name"]["field"] == "student_name"
    assert guessed["Name"]["confidence"] == 1.0


def test_unknown_template_header_is_flagged_for_review():
    guessed = guess_mapping(["Unrecognized Column XQZ"])
    assert guessed["Unrecognized Column XQZ"]["needs_review"] is True
