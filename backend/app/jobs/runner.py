"""Single-worker in-process job runner.

Jobs persist to the `jobs` table; only one runs at a time, enforced here
(not by the DB) so the API layer can return 409 immediately. Kept behind
this small interface so swapping to a real queue later would only touch
this module.
"""

import json
import threading
import traceback
import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy import text

from app.db.session import engine


class JobAlreadyRunning(Exception):
    def __init__(self, job_id: str) -> None:
        super().__init__(f"job {job_id} is already running")
        self.job_id = job_id


class JobRunner:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._current_job_id: str | None = None

    def is_busy(self) -> bool:
        with self._lock:
            return self._current_job_id is not None

    def submit(self, job_type: str, params: dict, fn: Callable[[], Any]) -> str:
        with self._lock:
            if self._current_job_id is not None:
                raise JobAlreadyRunning(self._current_job_id)
            job_id = str(uuid.uuid4())
            self._current_job_id = job_id

        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO jobs (id, type, status, params) "
                    "VALUES (:id, :type, 'running', CAST(:params AS jsonb))"
                ),
                {"id": job_id, "type": job_type, "params": json.dumps(params)},
            )

        threading.Thread(target=self._run, args=(job_id, fn), daemon=True).start()
        return job_id

    def _run(self, job_id: str, fn: Callable[[], Any]) -> None:
        try:
            result = fn()
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "UPDATE jobs SET status = 'succeeded', result = CAST(:result AS jsonb), "
                        "finished_at = now() WHERE id = :id"
                    ),
                    {"id": job_id, "result": json.dumps(result or {})},
                )
        except Exception:
            error = traceback.format_exc()
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "UPDATE jobs SET status = 'failed', error = :error, "
                        "finished_at = now() WHERE id = :id"
                    ),
                    {"id": job_id, "error": error},
                )
        finally:
            with self._lock:
                self._current_job_id = None

    def get_job(self, job_id: str) -> dict | None:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT * FROM jobs WHERE id = :id"), {"id": job_id}).first()
        return dict(row._mapping) if row else None


job_runner = JobRunner()
