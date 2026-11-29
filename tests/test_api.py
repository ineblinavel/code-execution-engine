import uuid

PROBLEM = {
    "title": "A + B",
    "description": "Read two integers and print their sum.",
    "time_limit_ms": 1000,
    "test_cases": [{"input": "1 2", "expected_output": "3", "is_sample": True}],
}


def create_problem(client) -> str:
    response = client.post("/problems", json=PROBLEM)
    assert response.status_code == 201
    return response.json()["id"]


def test_create_and_get_problem(client):
    problem_id = create_problem(client)

    response = client.get(f"/problems/{problem_id}")

    assert response.status_code == 200
    assert response.json()["title"] == "A + B"


def test_problem_requires_at_least_one_test_case(client):
    response = client.post("/problems", json={**PROBLEM, "test_cases": []})
    assert response.status_code == 422


def test_get_unknown_problem_returns_404(client):
    assert client.get(f"/problems/{uuid.uuid4()}").status_code == 404


def test_submission_is_persisted_and_enqueued(client, enqueued):
    problem_id = create_problem(client)

    response = client.post(
        "/submissions",
        json={"problem_id": problem_id, "language": "cpp", "source_code": "int main(){}"},
    )

    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "PENDING"
    assert enqueued == [body["id"]]

    detail = client.get(f"/submissions/{body['id']}").json()
    assert detail["problem_id"] == problem_id
    assert detail["execution_time_ms"] is None


def test_submission_rejects_unsupported_language(client, enqueued):
    problem_id = create_problem(client)

    response = client.post(
        "/submissions",
        json={"problem_id": problem_id, "language": "brainfuck", "source_code": "+"},
    )

    assert response.status_code == 422
    assert enqueued == []


def test_submission_to_unknown_problem_returns_404(client, enqueued):
    response = client.post(
        "/submissions",
        json={"problem_id": str(uuid.uuid4()), "language": "cpp", "source_code": "int main(){}"},
    )

    assert response.status_code == 404
    assert enqueued == []


def test_health_reports_database_ok(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
