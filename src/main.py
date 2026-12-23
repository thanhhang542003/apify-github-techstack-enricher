"""Apify Actor wrapper for GitHub Tech-Stack Enricher."""
from __future__ import annotations

from apify import Actor
from .enricher import run_enricher_job


async def main() -> None:
    async with Actor:
        actor_input = await Actor.get_input() or {}
        Actor.log.info("Running GitHub Repo Tech-Stack & MCP Signal Enricher")
        items = run_enricher_job(actor_input)
        charged = 0
        for item in items:
            await Actor.push_data(item)
            if item.get("status") != "ok":
                continue
            try:
                charge = await Actor.charge(event_name="repo-enriched", count=1)
                charged += 1
                if getattr(charge, "event_charge_limit_reached", False):
                    Actor.log.warning("Spending limit reached, stopping further enrichment.")
                    break
            except Exception:
                pass
        Actor.log.info(f"Completed enrichment: {len(items)} record(s) pushed, {charged} billable")
