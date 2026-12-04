from __future__ import annotations

from fastapi import APIRouter, Depends, Path, Query

from app.api.dependencies import get_api_settings, get_job_catalog, get_matching_application_service
from app.api.presenters import job_summary
from app.api.schemas import (
    FacetValue,
    JobDetailResponse,
    JobFacetsResponse,
    JobListResponse,
)
from app.api.settings import APISettings
from app.services.job_catalog import JobCatalog
from app.services.matching.application import MatchingApplicationService

router = APIRouter(prefix="/jobs", tags=["Jobs"])


@router.get(
    "",
    response_model=JobListResponse,
    summary="List or search catalog jobs",
)
def list_jobs(
    category: str | None = Query(default=None, max_length=120),
    q: str | None = Query(default=None, max_length=200),
    workplace: str | None = Query(default=None, pattern="^(onsite|hybrid|remote|unknown)$"),
    location: str | None = Query(default=None, max_length=120),
    company: str | None = Query(default=None, max_length=200),
    offset: int = Query(default=0, ge=0, le=100_000),
    limit: int = Query(default=50, ge=1, le=200),
    service: MatchingApplicationService = Depends(get_matching_application_service),
) -> JobListResponse:
    jobs, total = service.list_jobs(
        category=category,
        query=q,
        offset=offset,
        limit=limit,
        workplace=workplace,
        location=location,
        company=company,
    )
    return JobListResponse(
        jobs=[job_summary(job) for job in jobs],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/facets",
    response_model=JobFacetsResponse,
    summary="Filter values with counts for the job catalog",
)
def job_facets(
    catalog: JobCatalog = Depends(get_job_catalog),
    settings: APISettings = Depends(get_api_settings),
) -> JobFacetsResponse:
    facets = catalog.facets()
    jobs = catalog.all_jobs()
    return JobFacetsResponse(
        total=len(jobs),
        live=bool(jobs) and jobs[0].source != "dataset",
        max_age_days=(
            settings.jobs_max_age_days
            if settings.jobs_catalog_source != "dataset" and settings.jobs_max_age_days > 0
            else None
        ),
        **{
            name: [FacetValue(value=value[:200], count=count) for value, count in values]
            for name, values in facets.items()
        },
    )


@router.get(
    "/{job_id}",
    response_model=JobDetailResponse,
    summary="Get a catalog job by ID",
)
def get_job(
    job_id: str = Path(min_length=1, max_length=120),
    service: MatchingApplicationService = Depends(get_matching_application_service),
) -> JobDetailResponse:
    job = service.get_job(job_id)
    return JobDetailResponse(
        job=job_summary(job),
        description=job.description,
        responsibilities=list(job.responsibilities),
        qualifications=list(job.qualifications),
        other_skills=list(job.other_skills[:200]),
    )
