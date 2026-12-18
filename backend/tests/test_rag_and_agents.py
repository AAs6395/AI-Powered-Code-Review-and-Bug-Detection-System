"""Integration tests for ingestion, hybrid RAG, LangGraph multi-agent review, patches, and test runner."""

import io
import zipfile

from fastapi.testclient import TestClient

from tests.conftest import register_and_login


def _build_sample_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "calculator.py",
            (
                "def divide_numbers(a: float, b: float) -> float:\n"
                "    \"\"\"Divide two numbers safely.\"\"\"\n"
                "    if b == 0:\n"
                "        raise ValueError('Cannot divide by zero')\n"
                "    return a / b\n\n"
                "def buggy_lookup(data: dict, key: str):\n"
                "    try:\n"
                "        if key == None:\n"
                "            return None\n"
                "        return data.get(key)\n"
                "    except:\n"
                "        return None\n"
            ),
        )
        zf.writestr("node_modules/ignored.js", "eval('should be ignored');")
        zf.writestr(".env", "SECRET_KEY=should_be_ignored")
    return buf.getvalue()


def test_full_zip_ingest_rag_review_patch_and_test_flow(client: TestClient):
    token = register_and_login(client, "raguser@example.com", "raguser")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. ZIP upload (filters node_modules and .env)
    zip_bytes = _build_sample_zip()
    up_resp = client.post(
        "/api/repositories/import/zip",
        headers=headers,
        data={"name": "calc-demo"},
        files={"file": ("calc.zip", zip_bytes, "application/zip")},
    )
    assert up_resp.status_code == 201
    repo = up_resp.json()
    repo_id = repo["id"]
    assert repo["file_count"] == 1

    # 2. Directory tree & file content
    tree_resp = client.get(f"/api/repositories/{repo_id}/tree", headers=headers)
    assert tree_resp.status_code == 200
    assert len(tree_resp.json()) == 1

    # 3. Hybrid RAG search & codebase chat
    search_resp = client.post(
        f"/api/rag/repositories/{repo_id}/search",
        headers=headers,
        json={"query": "divide_numbers zero", "top_k": 5},
    )
    assert search_resp.status_code == 200
    assert search_resp.json()["count"] >= 1
    assert search_resp.json()["results"][0]["file_path"] == "calculator.py"

    chat_resp = client.post(
        f"/api/rag/repositories/{repo_id}/chat",
        headers=headers,
        json={"question": "What does divide_numbers do?", "llm_provider": "local_heuristic"},
    )
    assert chat_resp.status_code == 200
    assert len(chat_resp.json()["citations"]) >= 1

    # 4. Multi-agent LangGraph review
    rev_resp = client.post(
        f"/api/analysis/repositories/{repo_id}/review",
        headers=headers,
        json={"llm_provider": "local_heuristic", "include_ai_review": True, "generate_patches": True},
    )
    assert rev_resp.status_code == 200
    session = rev_resp.json()
    assert session["status"] == "completed"
    assert session["total_issues"] >= 2

    # Check agent execution logs
    agents_resp = client.get(
        f"/api/analysis/repositories/{repo_id}/sessions/{session['id']}/agents",
        headers=headers,
    )
    assert agents_resp.status_code == 200
    assert len(agents_resp.json()) >= 10

    # 5. Patch approval workflow
    patches_resp = client.get(f"/api/analysis/repositories/{repo_id}/patches", headers=headers)
    assert patches_resp.status_code == 200
    patches = patches_resp.json()
    assert len(patches) >= 1
    patch_id = patches[0]["id"]
    dec_resp = client.post(
        f"/api/analysis/repositories/{repo_id}/patches/{patch_id}/decision",
        headers=headers,
        json={"decision": "approved", "apply_to_workspace": False},
    )
    assert dec_resp.status_code == 200
    assert dec_resp.json()["approval_status"] == "approved"

    # 6. Automated test generation & explicit-approval sandbox execution
    gen_resp = client.post(
        f"/api/tests/repositories/{repo_id}/generate",
        headers=headers,
        json={"file_path": "calculator.py", "llm_provider": "local_heuristic"},
    )
    assert gen_resp.status_code == 200
    tc_id = gen_resp.json()["id"]

    # Rejected if user_approved_execution=False
    unapproved = client.post(
        f"/api/tests/repositories/{repo_id}/execute",
        headers=headers,
        json={"test_case_id": tc_id, "user_approved_execution": False},
    )
    assert unapproved.status_code == 400

    # Executed when approved
    exec_resp = client.post(
        f"/api/tests/repositories/{repo_id}/execute",
        headers=headers,
        json={"test_case_id": tc_id, "user_approved_execution": True},
    )
    assert exec_resp.status_code == 200
    assert exec_resp.json()["status"] in ("passed", "failed")
