import logging
from dataclasses import replace
from pathlib import Path

from timbre import storage
from timbre.jobs.job import Job

log = logging.getLogger(__name__)


class JobStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    async def add(self, job: Job) -> Job:
        rows = await storage.run(
            self._path, "INSERT INTO jobs (data) VALUES (?) RETURNING id", (job.to_json(),)
        )
        return replace(job, id=rows[0]["id"])

    async def update(self, job: Job) -> None:
        await storage.run(self._path, "UPDATE jobs SET data = ? WHERE id = ?", (job.to_json(), job.id))

    async def pending(self) -> list[Job]:
        rows = await storage.run(self._path, "SELECT id, data FROM jobs ORDER BY id")
        jobs = []
        for row in rows:
            try:
                jobs.append(Job.from_json(row["data"], row["id"]))
            except (ValueError, TypeError, KeyError, RecursionError):
                log.warning("dropped unreadable job row %s", row["id"])
                await self.remove(row["id"])
        return jobs

    async def remove(self, job_id: int) -> None:
        await storage.run(self._path, "DELETE FROM jobs WHERE id = ?", (job_id,))
