from backend.tests.conftest import bearer


def test_admin_student_list_is_school_scoped(client, world, tokens):
    response = client.get("/api/admin/students", headers=bearer(tokens["admin_a"]))
    assert response.status_code == 200
    names = {row["name"] for row in response.json()["students"]}
    assert "Aisha Nakato" in names
    assert "Diana Akello" not in names


def test_admin_cannot_change_another_schools_student(client, world, tokens):
    response = client.put(
        f"/api/admin/students/{world['student_b'].id}",
        headers=bearer(tokens["admin_a"]),
        json={"name": "Changed", "class_name": "S4 Blue", "parent_phone": "+256700000003"},
    )
    assert response.status_code == 404


def test_admin_teacher_list_is_school_scoped(client, world, tokens):
    response = client.get("/api/admin/teachers", headers=bearer(tokens["admin_a"]))
    assert response.status_code == 200
    names = {row["name"] for row in response.json()["teachers"]}
    assert "Teacher Alpha" in names
    assert "Teacher Beta" not in names


def test_admin_cannot_revoke_another_schools_teacher(client, world, tokens):
    response = client.post(
        f"/api/admin/teachers/{world['teacher_b'].id}/revoke",
        headers=bearer(tokens["admin_a"]),
    )
    assert response.status_code == 404


def test_admin_submission_list_is_school_scoped(client, world, tokens):
    response = client.get("/api/admin/submissions", headers=bearer(tokens["admin_a"]))
    assert response.status_code == 200
    ids = {row["id"] for row in response.json()["submissions"]}
    assert world["submission_b"].id not in ids


def test_admin_cannot_approve_another_schools_submission(client, world, tokens):
    response = client.post(
        f"/api/admin/submissions/{world['submission_b'].id}/approve",
        headers=bearer(tokens["admin_a"]),
    )
    assert response.status_code == 404


def test_admin_cannot_query_another_schools_submission(client, world, tokens):
    response = client.post(
        f"/api/admin/submissions/{world['submission_b'].id}/query",
        headers=bearer(tokens["admin_a"]),
        json={"message": "Please review"},
    )
    assert response.status_code == 404
