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

    def test_raw_manifest_fetch_and_rate_limit_no_charge(self):
        import asyncio, sys, types
        from unittest.mock import patch

        calls = []
        def fake_json(url, token=""):
            calls.append(url)
            if url.endswith("/repos/acme/raw-app"):
                return 200, {
                    "full_name": "acme/raw-app", "default_branch": "main",
                    "language": "Python", "license": {"spdx_id": "MIT"}, "archived": False,
                }
            if url.endswith("/contents"):
                return 200, [{"name": "README.md"}, {"name": "pyproject.toml"}]
            if url.endswith("/languages"):
                return 200, {"Python": 5000}
            raise AssertionError(f"Should not call REST contents for manifest: {url}")

        raw_calls = []
        def fake_text(url):
            raw_calls.append(url)
            return 200, '[project]\ndependencies = ["fastmcp>=0.4", "pydantic"]'

        out = enrich_repo("acme/raw-app", fetch_json=fake_json, fetch_text=fake_text)
        self.assertEqual(out["status"], "ok")
        self.assertIn("FastMCP", out["frameworks"])
        self.assertTrue(raw_calls[0].startswith("https://raw.githubusercontent.com/acme/raw-app/main/"))
        self.assertEqual(len(calls), 3)

        rl = enrich_repo("acme/limited", fetch_json=lambda u, t="": (403, None))
        self.assertEqual(rl["status"], "error")
        self.assertTrue(rl["rateLimited"])

        # Verify Actor.charge is skipped on error items
        charged_events = []
        pushed = []
        fake_apify = types.ModuleType("apify")
        class FakeActor:
            log = types.SimpleNamespace(info=lambda *a: None, warning=lambda *a: None)
            async def __aenter__(self): return self
            async def __aexit__(self, *a): return False
            async def get_input(self): return {"repos": ["acme/ok", "acme/err"]}
            async def push_data(self, item): pushed.append(item)
            async def charge(self, event_name, count=1):
                charged_events.append((event_name, count))
                return types.SimpleNamespace(event_charge_limit_reached=False)
        fake_apify.Actor = FakeActor()
        with patch.dict(sys.modules, {"apify": fake_apify}):
            sys.modules.pop("src.main", None)
            import src.main as m
            with patch.object(m, "run_enricher_job", return_value=[{"status": "ok"}, {"status": "error"}]):
                asyncio.run(m.main())
        self.assertEqual(len(pushed), 2)
        self.assertEqual(charged_events, [("repo-enriched", 1)])


if __name__ == "__main__":
    unittest.main()
