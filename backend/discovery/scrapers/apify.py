"""Apify scraper adapter - Primary source.

Follows the scraper contract from the PRD/Architecture docs:
- Input: niche, location, filters, max_leads
- Output: list of leads in fixed shape + raw payload
- Failure: raises clear error type (blocked, timeout, empty, unknown)
- Cost: reports what the call cost

The actual Apify API integration would use the Apify SDK,
but for v1 we implement the interface shape only.
"""

from typing import List, Tuple, Dict, Any, Optional


def apify_scraper(
    niche: str,
    city: str,
    filters: dict,
    max_leads: int = 50,
) -> Tuple[List[Dict[str, Any]], Optional[float], Optional[str]]:
    """Run Apify actors for Google Maps and Instagram data.

    Returns:
        (leads_list, cost_estimate, error_type)
        - leads_list: list of dicts with lead fields
        - cost_estimate: approximate cost in credits (or dollars)
        - error_type: None on success, or "blocked"/"timeout"/"empty"/"unknown"
    """
    # TODO: Integrate with actual Apify API
    # For v1, simulate based on availability and return appropriate results

    # Simulate: if we have data, return leads; otherwise try next source
    # In production, this would call: apify.actor().call().list_outputs()

    # For now, return empty to trigger fallback chain
    # Real implementation would call Apify actors and return real leads
    return [], 0.0, "empty"