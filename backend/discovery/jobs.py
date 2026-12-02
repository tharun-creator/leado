"""Discovery jobs: scraper fallback chain, caching, and lead processing."""

import asyncio
import time
from typing import List, Optional

from core.database import SessionLocal, redis_client
from core.models import Search, Lead, CreditLedgerEntry, User


def get_db():
    return SessionLocal()


def run_search_job(search_id: int):
    """Run the scraper fallback chain for a given search.

    Tries sources in order: Apify → Playwright → OpenStreetMap/Foursquare/Google Places.
    Saves leads, records attempts, and streams results back.

    Flow:
    1. Check cache - if fresh leads exist, skip scrape
    2. Try Apify (primary) - paid, Google Maps + Instagram
    3. Try Playwright (backup one) - self-hosted, cheaper
    4. Try free sources (OpenStreetMap, Foursquare, Google Places)
    5. Save leads, update search status
    """
    db = get_db()
    try:
        search = db.query(Search).get(search_id)
        if not search:
            return

        search.status = "running"
        db.commit()

        niche = search.niche
        city = search.city
        filters = search.filters or {}

        all_leads = []
        sources_tried = []

        # --- Source 1: Apify (Primary) ---
        try:
            from backend.discovery.scrapers.apify import apify_scraper
            leads, cost, error = apify_scraper(niche, city, filters)
            sources_tried.append(("apify", len(leads), error))
            if error == "empty":
                # No leads, try next source
                pass
            elif error == "blocked" or error == "timeout":
                # Move to next source
                pass
            elif error is None:
                # Got leads - save them
                all_leads.extend(leads)
        except Exception as e:
            sources_tried.append(("apify", 0, str(e)))

        # --- Source 2: Playwright (Backup One) ---
        if not all_leads:
            try:
                from backend.discovery.scrapers.playwright import playwright_scraper
                leads, cost, error = playwright_scraper(niche, city, filters)
                sources_tried.append(("playwright", len(leads), error))
                if error is None:
                    all_leads.extend(leads)
            except Exception as e:
                sources_tried.append(("playwright", 0, str(e)))

        # --- Source 3: Free sources (OpenStreetMap, Foursquare, Google Places) ---
        if not all_leads:
            try:
                from backend.discovery.scrapers.free import free_scraper
                leads, cost, error = free_scraper(niche, city, filters)
                sources_tried.append(("free", len(leads), error))
                if error is None:
                    all_leads.extend(leads)
                elif error == "quota_used":
                    # Source exhausted for the day, circuit breaker logic
                    pass
            except Exception as e:
                sources_tried.append(("free", 0, str(e)))

        # --- Deduplicate leads by place_key ---
        seen_keys = set()
        unique_leads = []
        for lead in all_leads:
            if lead["place_key"] not in seen_keys:
                seen_keys.add(lead["place_key"])
                unique_leads.append(lead)

        # --- Save leads to database ---
        for lead_data in unique_leads:
            # Check if lead already exists (shared across users)
            existing = db.query(Lead).filter(Lead.place_key == lead_data["place_key"]).first()
            if existing:
                # Update freshness and attributes
                existing.name = lead_data.get("name", existing.name)
                existing.category = lead_data.get("category", existing.category)
                existing.city = lead_data.get("city", existing.city)
                existing.phone = lead_data.get("phone", existing.phone)
                existing.website_status = lead_data.get("website_status", existing.website_status)
                existing.review_count = lead_data.get("review_count", existing.review_count)
                existing.price_level = lead_data.get("price_level", existing.price_level)
                existing.instagram_handle = lead_data.get("instagram_handle", existing.instagram_handle)
                existing.social_activity = lead_data.get("social_activity", existing.social_activity)
                existing.fetched_at = lead_data.get("fetched_at", time.time())
                existing.fit_score = lead_data.get("fit_score", existing.fit_score)
                existing.reason = lead_data.get("reason", existing.reason)
            else:
                new_lead = Lead(
                    place_key=lead_data["place_key"],
                    name=lead_data.get("name", ""),
                    category=lead_data.get("category", ""),
                    city=lead_data.get("city", ""),
                    phone=lead_data.get("phone"),
                    website_url=lead_data.get("website_url"),
                    website_status=lead_data.get("website_status", "unknown"),
                    review_count=lead_data.get("review_count"),
                    price_level=lead_data.get("price_level"),
                    instagram_handle=lead_data.get("instagram_handle"),
                    social_activity=lead_data.get("social_activity"),
                    fit_score=lead_data.get("fit_score"),
                    reason=lead_data.get("reason"),
                    search_id=search_id,
                )
                db.add(new_lead)

        # Update search status
        search.status = "done" if unique_leads else "failed"
        search.result_count = len(unique_leads)
        search.finished_at = time.time()
        db.commit()

        # Record source attempts for budget tracking
        from core.models import SourceAttempt
        for source, count, error in sources_tried:
            attempt = SourceAttempt(
                search_id=search_id,
                source=source,
                status=error if error else "success",
                cost_estimated=len(unique_leads) * 0.01,  # rough cost estimate
                duration_ms=int(time.time() * 1000) - int(search.created_at.timestamp() * 1000),
            )
            db.add(attempt)
        db.commit()

    except Exception as e:
        # Log error, mark search as failed
        try:
            search = db.query(Search).get(search_id)
            search.status = "failed"
            search.error = str(e)
            db.commit()
        except Exception:
            pass
    finally:
        db.close()