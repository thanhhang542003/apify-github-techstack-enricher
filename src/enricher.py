"""GitHub API repository enricher with framework, AI/MCP, Docker, CI & health scoring."""
from __future__ import annotations

import base64
import json
import re
from datetime import datetime, timezone
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

_REPO_SLUG_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")
_URL_REPO_RE = re.compile(r"github\.com/([A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100})")

_DEP_PATTERNS: dict[str, str] = {
    "react": "React",
    "next": "Next.js",
    "vue": "Vue",
    "svelte": "Svelte",
    "tailwindcss": "TailwindCSS",
    "prisma": "Prisma",
    "@supabase": "Supabase",
    "playwright": "Playwright",
    "@modelcontextprotocol": "MCP SDK",
    "fastmcp": "FastMCP",
    "mcp": "MCP",
    "fastapi": "FastAPI",
    "django": "Django",
    "flask": "Flask",
    "langchain": "LangChain",
    "langgraph": "LangGraph",
    "openai": "OpenAI SDK",
    "anthropic": "Anthropic SDK",
    "apify": "Apify SDK",
    "pydantic": "Pydantic",
    "pytest": "Pytest",
    "express": "Express",
    "hono": "Hono",
    "typescript": "TypeScript",
}


def normalize_repo_slug(raw: str) -> str | None:
    s = str(raw or "").strip()
    if not s:
        return None
    m = _URL_REPO_RE.search(s)
    if m:
        s = m.group(1)
    s = s.removesuffix(".git").strip("/")
    if ".." in s or not _REPO_SLUG_RE.match(s):
        return None
    return s


def _default_fetch_json(url: str, token: str = "", timeout: int = 10) -> tuple[int, Any]:
    headers = {
        "User-Agent": "ApifyGitHubTechstackEnricher/1.0 (+https://apify.com/toanhang0504)",
        "Accept": "application/vnd.github+json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = Request(url, headers=headers)
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read(2 * 1024 * 1024)
            return resp.status, json.loads(raw.decode("utf-8", errors="replace"))
    except HTTPError as exc:
        return exc.code, None
    except (URLError, json.JSONDecodeError, TimeoutError, OSError):
        return 502, None


def _default_fetch_text(url: str, timeout: int = 10) -> tuple[int, str | None]:
    headers = {
        "User-Agent": "ApifyGitHubTechstackEnricher/1.0 (+https://apify.com/toanhang0504)",
        "Accept": "text/plain,*/*;q=0.5",
    }
    req = Request(url, headers=headers)
    try:
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read(256 * 1024)
            return resp.status, raw.decode("utf-8", errors="replace")
    except HTTPError as exc:
        return exc.code, None
    except (URLError, TimeoutError, OSError):
        return 502, None


def detect_frameworks_from_manifest(text: str) -> list[str]:
    low = str(text or "").lower()
    found: list[str] = []
    seen: set[str] = set()
    for needle, label in _DEP_PATTERNS.items():
        if label in seen:
            continue
        if re.search(rf'(?:["\'\s,^~@>/]|^){re.escape(needle)}(?:["\'\s=<>~:,/]|$)', low):
            seen.add(label)
            found.append(label)
    return sorted(found)


def compute_health(meta: dict[str, Any], signals: dict[str, bool], days_since_push: int | None) -> tuple[int, str, str]:
    score = 50
    if signals.get("readme"):
        score += 10
    if signals.get("license"):
        score += 10
    if signals.get("tests"):
        score += 10
    if signals.get("githubActions"):
        score += 10
    if days_since_push is not None:
        if days_since_push <= 30:
            score += 10
        elif days_since_push > 365:
            score -= 20
    if meta.get("archived"):
        score -= 30
    score = max(0, min(100, score))
    if score >= 90:
        grade = "A"
    elif score >= 80:
        grade = "B"
    elif score >= 70:
        grade = "C"
    elif score >= 55:
        grade = "D"
    else:
        grade = "F"
    if meta.get("archived"):
        activity = "archived"
    elif days_since_push is None:
        activity = "unknown"
    elif days_since_push <= 30:
        activity = "active"
    elif days_since_push <= 180:
        activity = "maintained"
    else:
        activity = "stale"
    return score, grade, activity


def enrich_repo(
    raw_repo: str,
    token: str = "",
    include_manifests: bool = True,
    fetch_json: Callable[[str, str], tuple[int, Any]] | None = None,
    fetch_text: Callable[[str], tuple[int, str | None]] | None = None,
) -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    slug = normalize_repo_slug(raw_repo)
    if not slug:
        return {"input": raw_repo, "status": "error", "error": "Invalid owner/repo format", "fetchedAt": now_iso}

    custom_json = fetch_json is not None
    fn = fetch_json or (lambda u, t: _default_fetch_json(u, t))
    tfn = fetch_text or (None if custom_json else _default_fetch_text)
    base = f"https://api.github.com/repos/{slug}"
    code, meta = fn(base, token)
    if code == 403:
        return {
            "repo": slug,
            "status": "error",
            "rateLimited": True,
            "error": "GitHub API HTTP 403 (rate limit - pass githubToken for 5,000 req/hr)",
            "fetchedAt": now_iso,
        }
    if code != 200 or not isinstance(meta, dict):
        return {"repo": slug, "status": "error", "error": f"GitHub API HTTP {code}", "fetchedAt": now_iso}

    c_code, contents = fn(f"{base}/contents", token)
    entries = {str(e.get("name") or "").lower() for e in contents} if (c_code == 200 and isinstance(contents, list)) else set()
    if c_code == 403:
        languages = [meta["language"]] if meta.get("language") else []
    else:
        l_code, langs_raw = fn(f"{base}/languages", token)
        languages = list(langs_raw.keys())[:10] if (l_code == 200 and isinstance(langs_raw, dict)) else ([meta["language"]] if meta.get("language") else [])

    signals = {
        "readme": any(n.startswith("readme") for n in entries),
        "license": bool((meta.get("license") or {}).get("spdx_id")),
        "dockerfile": any(n in entries for n in ("dockerfile", "docker-compose.yml", "docker-compose.yaml")),
        "githubActions": ".github" in entries,
        "mcpConfig": any(n in entries for n in (".mcp.json", "mcp.json", "server.json")),
        "kubernetes": any(n in entries for n in ("k8s", "helm", "kubernetes")),
        "terraform": any(n.endswith(".tf") or n == "terraform" for n in entries),
        "tests": any(n in entries for n in ("tests", "test", "__tests__", "spec")),
        "nodejs": "package.json" in entries,
        "python": any(n in entries for n in ("pyproject.toml", "requirements.txt", "setup.py")),
        "rust": "cargo.toml" in entries,
        "go": "go.mod" in entries,
        "bun": any(n in entries for n in ("bun.lock", "bun.lockb", "bunfig.toml")),
    }

    default_branch = str(meta.get("default_branch") or "main").strip() or "main"
    frameworks: set[str] = set()
    if include_manifests:
        for mf in ("package.json", "pyproject.toml", "requirements.txt"):
            if mf not in entries:
                continue
            if tfn is not None:
                # Zero GitHub REST API quota cost via raw.githubusercontent.com
                rc, text_body = tfn(f"https://raw.githubusercontent.com/{slug}/{default_branch}/{mf}")
                if rc == 200 and text_body:
                    frameworks.update(detect_frameworks_from_manifest(text_body[:50000]))
            else:
                mc, mdata = fn(f"{base}/contents/{mf}", token)
                if mc == 200 and isinstance(mdata, dict) and mdata.get("content"):
                    try:
                        decoded = base64.b64decode(mdata["content"]).decode("utf-8", errors="replace")[:50000]
                        frameworks.update(detect_frameworks_from_manifest(decoded))
                    except Exception:
                        pass
    if signals["dockerfile"]:
        frameworks.add("Docker")
    if signals["githubActions"]:
        frameworks.add("GitHub Actions")
    if signals["mcpConfig"]:
        frameworks.add("MCP")
    if signals["rust"]:
        frameworks.add("Rust")
    if signals["go"]:
        frameworks.add("Go")
    if signals["bun"]:
        frameworks.add("Bun")

    pushed_at = meta.get("pushed_at") or ""
    days_since_push: int | None = None
    if pushed_at:
        try:
            dt = datetime.fromisoformat(pushed_at.replace("Z", "+00:00"))
            days_since_push = max(0, int((datetime.now(timezone.utc) - dt).total_seconds() // 86400))
        except ValueError:
            pass

    health_score, health_grade, activity = compute_health(meta, signals, days_since_push)

    return {
        "repo": meta.get("full_name") or slug,
        "status": "ok",
        "url": meta.get("html_url") or f"https://github.com/{slug}",
        "description": str(meta.get("description") or "")[:400],
        "stars": int(meta.get("stargazers_count") or 0),
        "forks": int(meta.get("forks_count") or 0),
        "openIssues": int(meta.get("open_issues_count") or 0),
        "watchers": int(meta.get("subscribers_count") or 0),
        "defaultBranch": meta.get("default_branch") or "main",
        "license": (meta.get("license") or {}).get("spdx_id"),
        "archived": bool(meta.get("archived")),
        "topics": list(meta.get("topics") or [])[:15],
        "primaryLanguage": meta.get("language"),
        "languages": languages,
        "frameworks": sorted(frameworks),
        "stackSignals": signals,
        "hasMcpSignal": bool(signals["mcpConfig"] or "MCP" in frameworks or "MCP SDK" in frameworks or "FastMCP" in frameworks),
        "pushedAt": pushed_at,
        "daysSincePush": days_since_push,
        "activityStatus": activity,
        "healthScore": health_score,
        "healthGrade": health_grade,
        "fetchedAt": now_iso,
    }


def run_enricher_job(actor_input: dict[str, Any]) -> list[dict[str, Any]]:
    repos = actor_input.get("repos") or ["modelcontextprotocol/servers", "apify/apify-sdk-python"]
    max_repos = max(1, min(500, int(actor_input.get("maxRepos") or 50)))
    include_manifests = bool(actor_input.get("includeManifestDeps", True))
    token = str(actor_input.get("githubToken") or "").strip()

    seen: set[str] = set()
    items: list[dict[str, Any]] = []
    consec_403 = 0
    for raw in list(repos):
        if len(items) >= max_repos:
            break
        slug = normalize_repo_slug(raw) or str(raw)
        if slug.lower() in seen:
            continue
        seen.add(slug.lower())
        if consec_403 >= 2:
            items.append({
                "repo": slug,
                "status": "error",
                "rateLimited": True,
                "error": "Stopped early after consecutive GitHub API 403 rate limits - pass githubToken",
                "fetchedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            })
            continue
        rec = enrich_repo(raw, token=token, include_manifests=include_manifests)
        if rec.get("rateLimited"):
            consec_403 += 1
        else:
            consec_403 = 0
        items.append(rec)
    return items
