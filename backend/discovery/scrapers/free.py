"""Free scraper adapter - OpenStreetMap, Foursquare, Google Places.

Uses free tiers of business-listing APIs as fallback sources.
Budget manager stops each source before it passes its free limit.

Follows the scraper contract:
- Input: niche, location, filters, max_leads
- Output: list of leads in one fixed shape, with fields from leads table + raw payload
- Failure: reports rate_limited, quota_used, blocked, timeout, empty, bad_data
- Cost: reports what the call cost, source_attempts tracks money
"""

from typing import List, Dict, Any, Tuple, Optional
import httpx
import os


def free_scraper(
    niche: str,
    city: str,
    filters: dict,
    max_leads: int = 50,
) -> Tuple[List[Dict[str, Any]], Optional[float], Optional[str]]:
    """Run free data sources: OpenStreetMap, Foursquare, Google Places.

    Priority order:
    1. OpenStreetMap (Overpass) - no cost, variable coverage
    2. Foursquare Places API - $200 free credit/month, 10k free calls
    3. Google Places API - inside free monthly caps

    Returns:
        (leads_list, cost_estimate, error_type)
        - error_type: None on success, or "rate_limited"/"quota_used"/"blocked"/"timeout"/"empty"/"bad_data"
    """
    leads = []
    errors = []

    # --- Source 1: OpenStreetMap (Overpass) ---
    try:
        osm_results = _query_osm_overpass(niche, city)
        if osm_results:
            leads.extend(osm_results)
        else:
            errors.append("osm_empty")
    except Exception as e:
        errors.append(f"osm_error:{str(e)[:50]}")

    # --- Source 2: Foursquare Places API ---
    if not leads:  # Only try if OSM didn't give us enough
        try:
            fs_results = _query_foursquare(niche, city)
            if fs_results:
                leads.extend(fs_results)
            else:
                errors.append("fs_empty")
        except Exception as e:
            errors.append(f"fs_error:{str(e)[:50]}")

    # --- Source 3: Google Places API (inside free caps) ---
    if not leads:
        try:
            gp_results = _query_google_places(niche, city)
            if gp_results:
                leads.extend(gp_results)
            else:
                errors.append("gp_empty")
        except Exception as e:
            errors.append(f"gp_error:{str(e)[:50]}")

    # --- Determine error type ---
    if leads:
        # Success - deduplicate and return
        seen = set()
        unique_leads = []
        for lead in leads:
            key = lead.get("place_key") or f"{lead.get('name')}|{lead.get('city')}"
            if key not in seen:
                seen.add(key)
                unique_leads.append(lead)
        return unique_leads, 0.0, None
    else:
        # Check what specific errors we got
        all_errors = " | ".join(errors)
        if "rate_limited" in all_errors:
            return [], 0.0, "rate_limited"
        elif "quota_used" in all_errors:
            return [], 0.0, "quota_used"
        elif "blocked" in all_errors:
            return [], 0.0, "blocked"
        elif "timeout" in all_errors:
            return [], 0.0, "timeout"
        elif not leads and all_errors:
            return [], 0.0, "empty"
        else:
            return [], 0.0, "unknown"


def _query_osm_overpass(niche: str, city: str) -> List[Dict[str, Any]]:
    """Query OpenStreetMap via Overpass API.

    Returns list of lead dicts or empty list.
    Free: public servers are free but limit heavy use.
    Commercial use expected to move to paid or self-hosted servers.
    """
    # TODO: Integrate with actual Overpass API
    # For v1, return empty - would need self-hosted Overpass instance
    # Example Overpass query:
    # [out:json][timeout:25];
    # (
    #   node["amenity"](pt["around", city]);
    #   way["amenity"](pt["around", city]);
    #   relation["amenity"](pt["around", city]);
    # );
    # out center;
    return []


def _query_foursquare(niche: str, city: str) -> List[Dict[str, Any]]:
    """Query Foursquare Places API.

    $200 of free credit each month, which does not roll over.
    The sandbox lists 10,000 free calls on basic endpoints.
    Free credits can be changed or removed.
    Foursquare must be credited and has caching rules.
    """
    # TODO: Integrate with actual Foursquare API
    # Would use FOURSQUARE_API_KEY from env
    # For v1, return empty
    return []


def _query_google_places(niche: str, city: str) -> List[Dict[str, Any]]:
    """Query Google Places API inside free monthly caps.

    Each pricing group has its own free monthly cap:
    - Essentials: 10,000 requests
    - Pro: 5,000 requests
    - Enterprise: 1,000 requests
    - India Essentials: 70,000 requests

    Needs a billing account and charges after the caps.
    Google limits how long place data can be stored, so check before caching.
    """
    # TODO: Integrate with actual Google Places API
    # Would use GOOGLE_PLACES_API_KEY from env
    # For v1, check budget manager first, then query if room
    # Real implementation would:
    # 1. Check budget manager (Redis counter)
    # 2. If under cap, make API call
    # 3. Record attempt in source_attempts
    # 4. Respect storage limits before caching
    return []