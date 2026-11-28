import asyncio
import sys
from pathlib import Path

# Ensure backend root is in path
backend_root = Path(__file__).resolve().parent
if str(backend_root) not in sys.path:
    sys.path.insert(0, str(backend_root))

from app.services.github_service import parse_github_pr_url, fetch_pr_details
from app.services.diff_service import analyze_affected_modules, prepare_diff_context, extract_changed_files
from app.services.ai_service import analyze_pr_with_ai
from app.models import PRAnalysisResponse, RiskItem, TestCaseItem, PRRequest
from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)

def test_endpoints_basic():
    print("\n--- Testing GET / and GET /health ---")
    res_root = client.get("/")
    assert res_root.status_code == 200
    print(f"GET / -> Status {res_root.status_code}, Body: {res_root.json()}")

    res_health = client.get("/health")
    assert res_health.status_code == 200
    print(f"GET /health -> Status {res_health.status_code}, Body: {res_health.json()}")

def test_invalid_urls():
    print("\n--- Testing Invalid GitHub URLs ---")
    bad_urls = [
        "https://google.com",
        "https://github.com/owner",
        "https://github.com/owner/repo",
        "not-a-url"
    ]
    for url in bad_urls:
        res = client.post("/api/analyze-pr", json={"url": url})
        assert res.status_code == 400
        print(f"POST /api/analyze-pr with '{url}' -> Status {res.status_code}, Detail: {res.json().get('detail')}")

def test_non_existent_pr():
    print("\n--- Testing Non-existent PR ---")
    fake_url = "https://github.com/octocat/Hello-World/pull/99999999"
    res = client.post("/api/analyze-pr", json={"url": fake_url})
    print(f"POST /api/analyze-pr for non-existent PR -> Status {res.status_code}, Detail: {res.json().get('detail')}")
    assert res.status_code in [404, 403]  # 404 or rate-limit 403

def test_valid_public_pr():
    print("\n--- Testing Valid Public PR Analysis ---")
    test_urls = [
        "https://github.com/supabase/auth-js/pull/842",
        "https://github.com/facebook/react/pull/31415",
    ]
    
    for url in test_urls:
        print(f"\nAnalyzing PR: {url}")
        res = client.post("/api/analyze-pr", json={"url": url})
        print(f"Response Status: {res.status_code}")
        if res.status_code == 200:
            data = res.json()
            print("Response Keys:", list(data.keys()))
            print("Title:", data.get("title"))
            print("Author:", data.get("author"))
            print("Status:", data.get("status"))
            print("Summary lines:", len(data.get("summary", [])))
            print("Change Type:", data.get("changeType"))
            print("Files Changed:", data.get("filesChanged"))
            print("Lines Added/Removed:", data.get("linesAdded"), "/", data.get("linesRemoved"))
            print("Affected Modules count:", len(data.get("affectedModules", [])))
            print("Risks count:", len(data.get("risks", [])))
            print("Test Cases count:", len(data.get("testCases", [])))
            print("Review Comment length:", len(data.get("reviewComment", "")))
            print("Changed Files list count:", len(data.get("changedFiles", [])))
            
            # Validate schema contract strictly
            assert "githubUrl" in data
            assert "repoName" in data
            assert "prNumber" in data
            assert "summary" in data and isinstance(data["summary"], list)
            assert "risks" in data and isinstance(data["risks"], list)
            assert "testCases" in data and isinstance(data["testCases"], list)
            assert "reviewComment" in data and isinstance(data["reviewComment"], str)
            assert "changedFiles" in data and isinstance(data["changedFiles"], list)
            
            if data["risks"]:
                first_risk = data["risks"][0]
                assert "category" in first_risk
                assert "level" in first_risk
                assert "text" in first_risk
                
            if data["testCases"]:
                first_tc = data["testCases"][0]
                assert "id" in first_tc
                assert "title" in first_tc
                assert "scenario" in first_tc
                assert "tag" in first_tc
                assert "expectedOutcome" in first_tc
                
            print(">> All Schema Validations PASSED for", url)
        else:
            print(f">> PR fetch resulted in status {res.status_code}: {res.json()}")

if __name__ == "__main__":
    test_endpoints_basic()
    test_invalid_urls()
    test_non_existent_pr()
    test_valid_public_pr()
    print("\nAll integration checks completed successfully!")
