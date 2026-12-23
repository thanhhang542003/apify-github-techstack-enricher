# GitHub Repo Tech-Stack, MCP & Health Enricher

**Batch-enrich public GitHub repositories with stars, forks, license, languages, framework/AI/MCP dependency signals, Docker/CI/Test hygiene, activity status, and A–F health scores.**

**Pricing: `$0.001` per repository (`$1.00` / 1,000 repos) — Pay-Per-Event (`repo-enriched`). Lightweight Python HTTP runtime (<128 MB, zero headless browser).**

---

## Why Use This Actor?
Perfect for **developer-tool lead generation, AI/MCP ecosystem mapping, open-source due diligence, and competitive intelligence**:
- **Stack & AI/MCP detection:** Detects `React`, `Next.js`, `FastAPI`, `Django`, `LangChain`, `LangGraph`, `OpenAI SDK`, `Anthropic SDK`, `MCP SDK`, `FastMCP`, `Docker`, `GitHub Actions`, `Kubernetes`, `Terraform`, `Bun`, `Rust`, `Go`, and more.
- **Health & activity scoring:** Flags `active`, `maintained`, `stale`, or `archived` repos with a `0–100` (`A–F`) hygiene score.
- **Bring your own token (optional):** Works unauthenticated for small batches or accepts an optional `githubToken` for 5,000 req/hr throughput.

---

## Pricing & Cost Estimate

| Volume | Event Price (`repo-enriched`) | Total Cost |
| --- | --- | --- |
| 50 repos | `$0.001` / repo | **`$0.05`** |
| 500 repos | `$0.001` / repo | **`$0.50`** |
| 1,000 repos | `$0.001` / repo | **`$1.00`** |

---

## Input Example

```json
{
  "repos": ["modelcontextprotocol/servers", "apify/apify-sdk-python"],
  "maxRepos": 10,
  "includeManifestDeps": true
}
```

| Field | Type | Default | Description |
| --- | --- | --- | --- |
| `repos` | `string[]` | `["modelcontextprotocol/servers", "apify/apify-sdk-python"]` | `owner/repo` slugs or full GitHub URLs |
| `maxRepos` | `integer` | `50` | Max repos enriched per run (`1`–`500`) |
| `includeManifestDeps` | `boolean` | `true` | Inspect root `package.json`/`pyproject.toml`/`requirements.txt` for frameworks & AI SDKs |
| `githubToken` | `string` | optional | Optional GitHub PAT for higher API quota |

---

## Output Example

```json
{
  "repo": "modelcontextprotocol/servers",
  "status": "ok",
  "url": "https://github.com/modelcontextprotocol/servers",
  "description": "Model Context Protocol Servers",
  "stars": 72500,
  "forks": 8400,
  "openIssues": 120,
  "license": "MIT",
  "archived": false,
  "languages": ["TypeScript", "Python"],
  "frameworks": ["GitHub Actions", "MCP", "MCP SDK", "TypeScript"],
  "hasMcpSignal": true,
  "stackSignals": {
    "readme": true,
    "license": true,
    "dockerfile": false,
    "githubActions": true,
    "mcpConfig": false,
    "tests": false
  },
  "daysSincePush": 2,
  "activityStatus": "active",
  "healthScore": 90,
  "healthGrade": "A",
  "fetchedAt": "2026-12-23T18:00:00Z"
}
```

---

## Use via Apify API or MCP Server

```python
from apify_client import ApifyClient

client = ApifyClient("<APIFY_TOKEN>")
run = client.actor("toanhang0504/github-techstack-enricher").call(run_input={
    "repos": ["modelcontextprotocol/servers", "apify/apify-sdk-python"],
    "includeManifestDeps": True,
})
for item in client.dataset(run["defaultDatasetId"]).iterate_items():
    print(item["repo"], item["stars"], item["frameworks"], item["healthGrade"])
```

- Hosted Apify MCP URL: `https://mcp.apify.com/?actors=toanhang0504/github-techstack-enricher`
- Instant single-repo HTTP alternative (**Base + Solana USDC via x402**): `https://mcp-audit-x402.thanhhang542003.workers.dev/v1/github/repo-intel?repo=modelcontextprotocol/servers` (`$0.003 USDC/call`).

## License & Support
Maintained by `ToanHangDev` (`toanhang0504`). Licensed under MIT.
