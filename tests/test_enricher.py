import base64
import unittest
from datetime import datetime, timezone
from src.enricher import detect_frameworks_from_manifest, enrich_repo, normalize_repo_slug


class TestTechstackEnricher(unittest.TestCase):
    def test_normalize_repo_slug(self):
        self.assertEqual(normalize_repo_slug("owner/repo"), "owner/repo")
        self.assertEqual(normalize_repo_slug("https://github.com/owner/repo.git"), "owner/repo")
        self.assertIsNone(normalize_repo_slug("../etc/passwd"))
        self.assertIsNone(normalize_repo_slug("not-a-slug"))

    def test_detect_frameworks(self):
        pkg = '{"dependencies": {"next": "15.0.0", "react": "19.0.0", "@modelcontextprotocol/sdk": "1.0.0", "openai": "4.0.0"}}'
        fw = detect_frameworks_from_manifest(pkg)
        for expected in ("Next.js", "React", "MCP SDK", "OpenAI SDK"):
            self.assertIn(expected, fw)

    def test_enrich_repo_mocked(self):
        pkg_b64 = base64.b64encode(b'{"dependencies":{"fastapi":"0.115.0","langchain":"0.3.0"}}').decode()

        def fake_fetch(url, token=""):
            if url.endswith("/repos/acme/ai-app"):
                return 200, {
                    "full_name": "acme/ai-app",
                    "description": "AI agent backend",
                    "html_url": "https://github.com/acme/ai-app",
                    "stargazers_count": 420,
                    "forks_count": 35,
                    "open_issues_count": 8,
                    "license": {"spdx_id": "MIT"},
                    "archived": False,
                    "topics": ["ai", "mcp"],
                    "language": "Python",
                    "pushed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
            if url.endswith("/contents"):
                return 200, [
                    {"name": "README.md"}, {"name": "Dockerfile"}, {"name": ".github"},
                    {"name": "tests"}, {"name": ".mcp.json"}, {"name": "package.json"},
                ]
            if url.endswith("/languages"):
                return 200, {"Python": 80000, "TypeScript": 10000}
            if url.endswith("/contents/package.json"):
                return 200, {"content": pkg_b64}
            return 404, None

        out = enrich_repo("acme/ai-app", fetch_json=fake_fetch)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["stars"], 420)
        self.assertTrue(out["hasMcpSignal"])
        self.assertEqual(out["healthScore"], 100)
        self.assertEqual(out["activityStatus"], "active")
        self.assertIn("FastAPI", out["frameworks"])
        self.assertIn("Docker", out["frameworks"])


if __name__ == "__main__":
    unittest.main()
