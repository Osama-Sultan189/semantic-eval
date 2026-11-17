from fastapi import APIRouter, HTTPException

from app.jobs.runner import job_runner

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}")
def get_job(job_id: str) -> dict:
    job = job_runner.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    return job
