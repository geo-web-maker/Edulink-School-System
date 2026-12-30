from backend.tests.conftest import bearer


def test_parent_can_read_own_child_results(client, world, tokens):
    response = client.get(
        f"/api/parent/results/{world['student_a'].id}",
        headers=bearer(tokens["parent_a"]),
        params={"term": "Term 1", "year": 2026},
    )
    assert response.status_code == 200
    assert response.json()["published"] is True


def test_parent_cannot_read_another_familys_results(client, world, tokens):
    response = client.get(
        f"/api/parent/results/{world['student_a_other'].id}",
        headers=bearer(tokens["parent_a"]),
    )
    assert response.status_code == 403


def test_parent_cannot_download_another_familys_pdf(client, world, tokens):
    response = client.get(
        f"/api/parent/results/{world['student_a_other'].id}/pdf",
        headers=bearer(tokens["parent_a"]),
    )
    assert response.status_code == 403


def test_parent_fees_blocked_with_402_when_bursar_module_not_on_plan(client, world, tokens):
    response = client.get(
        f"/api/parent/fees/{world['student_a'].id}",
        headers=bearer(tokens["parent_a"]),
    )
    assert response.status_code == 402
    assert response.json()["detail"]["module"] == "bursar"


def test_parent_cannot_read_another_familys_fees(client, db_session, world, tokens):
    from backend.models import SchoolFeature

    db_session.add(SchoolFeature(school_id=world["school_a"].id, feature="bursar", enabled=True))
    db_session.commit()
    response = client.get(
        f"/api/parent/fees/{world['student_a_other'].id}",
        headers=bearer(tokens["parent_a"]),
    )
    assert response.status_code == 403


def test_parent_cannot_read_another_schools_child(client, world, tokens):
    response = client.get(
        f"/api/parent/results/{world['student_b'].id}",
        headers=bearer(tokens["parent_a"]),
    )
    assert response.status_code == 403
