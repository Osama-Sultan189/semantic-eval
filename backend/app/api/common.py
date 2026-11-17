"""Shared helpers for the job-submitting endpoints (ingest, index)."""

from collections.abc import Callable
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel

from app.jobs.runner import JobAlreadyRunning, job_runner


class JobAccepted(BaseModel):
    job_id: str


def submit_job(job_type: str, params: dict, run: Callable[[], Any]) -> JobAccepted:
    try:
        job_id = job_runner.submit(job_type, params, run)
    except JobAlreadyRunning as exc:
        raise HTTPException(status_code=409, detail=f"job {exc.job_id} is already running") from exc
    return JobAccepted(job_id=job_id)
