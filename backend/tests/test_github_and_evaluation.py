"""Tests for mocked GitHub integration, analytics exports, and controlled benchmark evaluation."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from tests.conftest import register_and_login


def test_github_connect_pr_analysis_and_evaluation(client: TestClient):
    token = register_and_login(client, "evaluser@example.com", "evaluser")
    headers = {"Authorization": f"Bearer {token}"}

    # Mock GitHub user profile when connecting token
    with patch(
        "app.services.github_service.github_service.get_authenticated_user",
        return_value={"id": 42, "login": "octocat", "avatar_url": "https://example.com/a.png"},
    ):
        conn_resp = client.post(
            "/api/github/connect-token",
            headers=headers,
            json={"access_token": "ghp_mockedtokenvalue1234567890"},
        )
        assert conn_resp.status_code == 200
        assert conn_resp.json()["github_username"] == "octocat"

    # Run real controlled evaluation against benchmarks/vulnerable_sample_repo
    eval_resp = client.post(
        "/api/evaluation/run?llm_provider=local_heuristic",
        headers=headers,
    )
    assert eval_resp.status_code == 200
    ev = eval_resp.json()
    assert ev["recall"] > 0.5
    assert ev["retrieval_accuracy"] > 0.5
    assert ev["citation_correctness"] == 1.0

    # Verify analytics & JSON/PDF export on created benchmark repository
    repos = client.get("/api/repositories", headers=headers).json()
    bench_repo = next(r for r in repos if "vulnerable_sample_repo" in r["name"])
    rid = bench_repo["id"]

    ana_resp = client.get(f"/api/analytics/repositories/{rid}", headers=headers)
    assert ana_resp.status_code == 200
    assert "quality_score_details" in ana_resp.json()

    json_exp = client.get(f"/api/analytics/repositories/{rid}/export/json", headers=headers)
    assert json_exp.status_code == 200
    assert "issues" in json_exp.json()

    pdf_exp = client.get(f"/api/analytics/repositories/{rid}/export/pdf", headers=headers)
    assert pdf_exp.status_code == 200
    assert pdf_exp.content.startswith(b"%PDF")

    # PR diff analysis + human approval gate
    pr_resp = client.post(
        f"/api/github/repositories/{rid}/pull-requests/analyze",
        headers=headers,
        json={
            "pr_number": 7,
            "pr_title": "Add quick login",
            "head_branch": "feat/login",
            "base_branch": "main",
            "diff_text": "+API_KEY='ghp_1234567890abcdefghijklmnopqrstuvwx'\n+eval(user_input)\n",
        },
    )
    assert pr_resp.status_code == 200
    assert len(pr_resp.json()["suggestions"]) >= 2
