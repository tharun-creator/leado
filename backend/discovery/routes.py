"""Discovery routes: search endpoints, cache, and result streaming."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.database import SessionLocal, redis_client
from core.models import User, Search, Lead
from backend.discovery.jobs import run_search_job

get_db = lambda: SessionLocal()

router = APIRouter(tags=["discovery"])


@router.post("/searches")
def create_search(
    niche: str,
    city: str,
    filters: dict = None,
    user_id: int = Depends(lambda: 1),  # TODO: Extract from auth token
    db=Depends(get_db),
):
    """Start a new search and return a search ID.

    Queues a background job to run the scraper fallback chain.
    Results stream in as they arrive via GET /searches/{id}.
    Cache hit: same niche+city returns cached search ID immediately.
    """
    # Check cache first (same niche+city search should not trigger duplicate scrapes)
    cache_key = f"search:niche:{niche}:city:{city}"
    cached_search_id = redis_client.get(cache_key)

    if cached_search_id:
        # Return cached search results
        cached_search = db.query(Search).get(int(cached_search_id))
        if cached_search and cached_search.status == "done":
            leads = (
                db.query(Lead)
                .filter(Lead.search_id == cached_search.id)
                .order_by(Lead.fit_score.desc())
                .all()
            )
            lead_list = []
            for lead in leads:
                lead_list.append(
                    {
                        "id": lead.place_key,
                        "name": lead.name,
                        "category": lead.category,
                        "city": lead.city,
                        "phone": lead.phone,
                        "website_status": lead.website_status,
                        "fit_score": lead.fit_score,
                        "reason": lead.reason,
                    }
                )
            return {
                "search_id": cached_search.id,
                "status": "done",
                "results": lead_list,
                "total": len(lead_list),
                "from_cache": True,
            }
        elif cached_search:
            return {
                "search_id": cached_search.id,
                "status": cached_search.status,
                "results": [],
                "total": 0,
                "from_cache": True,
                "message": "Search in progress. Poll for updates.",
            }

    # Create new search record
    search = Search(
        user_id=user_id,
        niche=niche,
        city=city,
        filters=filters or {},
        status="queued",
    )
    db.add(search)
    db.commit()
    db.refresh(search)

    # Cache the search ID (with status) - 30 day freshness window
    redis_client.setex(cache_key, 30 * 24 * 60 * 60, str(search.id))

    # Queue background job to run scraper fallback chain
    run_search_job.delay(search.id)

    return {
        "search_id": search.id,
        "status": "queued",
        "results": [],
        "total": 0,
        "from_cache": False,
        "message": "Search started. Results will stream as they arrive. Poll GET /api/discovery/searches/{id} every 2-3 seconds.",
    }


@router.get("/searches/{search_id}")
def get_search_results(
    search_id: int,
    db=Depends(get_db),
):
    """Get search results so far.

    Poll this endpoint every 2-3 seconds, or switch to SSE later.
    Returns leads as they are scored and saved.
    """
    search = db.query(Search).get(search_id)
    if not search:
        raise HTTPException(status_code=404, detail="Search not found")

    if search.status == "queued":
        # Check if job has completed or has partial results
        # For now, return pending status
        return {
            "search_id": search.id,
            "status": "queued",
            "results": [],
            "message": "Search in progress. Poll again in a few seconds.",
        }

    if search.status == "running":
        # Return any results that have arrived so far
        from core.models import Lead
        leads = (
            db.query(Lead)
            .filter(Lead.search_id == search_id)
            .order_by(Lead.fit_score.desc())
            .all()
        )

        lead_list = []
        for lead in leads:
            lead_list.append(
                {
                    "id": lead.place_key,
                    "name": lead.name,
                    "category": lead.category,
                    "city": lead.city,
                    "phone": lead.phone,
                    "website_status": lead.website_status,
                    "fit_score": lead.fit_score,
                    "reason": lead.reason,
                }
            )

        return {
            "search_id": search.id,
            "status": "running",
            "results": lead_list,
            "total": len(lead_list),
            "message": f"{len(lead_list)} leads so far, more streaming in.",
        }

    # Search is done - return all results
    from core.models import Lead
    leads = (
        db.query(Lead)
        .filter(Lead.search_id == search_id)
        .order_by(Lead.fit_score.desc())
        .all()
    )

    lead_list = []
    for lead in leads:
        lead_list.append(
            {
                "id": lead.place_key,
                "name": lead.name,
                "category": lead.category,
                "city": lead.city,
                "phone": lead.phone,
                "website_status": lead.website_status,
                "fit_score": lead.fit_score,
                "reason": lead.reason,
            }
        )

    return {
        "search_id": search.id,
        "status": "done",
        "results": lead_list,
        "total": len(lead_list),
    }