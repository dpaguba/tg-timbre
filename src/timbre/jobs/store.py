from dataclasses import replace
from pathlib import Path

from timbre import storage
from timbre.jobs.job import Job


class JobStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    async def add(self, job: Job) -> Job:
        rows = await storage.run(
            self._path, "INSERT INTO jobs (data) VALUES (?) RETURNING id", (job.to_json(),)
        )
        return replace(job, id=rows[0]["id"])

    async def pending(self) -> list[Job]:
        rows = await storage.run(self._path, "SELECT id, data FROM jobs ORDER BY id")
        return [Job.from_json(row["data"], row["id"]) for row in rows]

    async def remove(self, job_id: int) -> None:
        await storage.run(self._path, "DELETE FROM jobs WHERE id = ?", (job_id,))
