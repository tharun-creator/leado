"""Playwright scraper adapter - Backup One.

Self-hosted scraper built with Playwright, with rotating proxies.
Cheaper per lead, but needs maintenance.

Follows the scraper contract:
- Input: niche, location, filters, max_leads
- Output: list of leads in one fixed shape, with the fields from the leads table, plus the raw payload
- Failure: it must raise a clear error type (blocked, timeout, empty, unknown) instead of returning silently empty
- Cost: it reports what the call cost, so source_attempts can track money
"""

from typing import List, Dict, Any, Tuple, Optional


def playwright_scraper(
    niche: str,
    city: str,
    filters: dict,
    max_leads: int = 50,
) -> Tuple[List[Dict[str, Any]], Optional[float], Optional[str]]:
    """Run self-hosted Playwright scraper with rotating proxies.

    Returns:
        (leads_list, cost_estimate, error_type)
    """
    # TODO: Integrate with actual Playwright scraper
    # For v1, return empty to trigger fallback or simulate results
    # Real implementation would use Playwright with stealth mode and proxies

    # Simulate: try free sources first since Playwright needs setup
    from backend.discovery.scrapers.free import free_scraper
    leads, cost, error = free_scraper(niche, city, filters)
    if error is None:
        return leads, cost, error
    
    # If free sources also empty, return error
    return [], 0.0, "empty"