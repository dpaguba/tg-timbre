import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from timbre import storage
from timbre.jobs.job import Job
from timbre.jobs.store import JobStore
from timbre.settings.model import ChatSettings

JOB = Job(
    chat_id=-100,
    message_id=7,
    file_id="voice-file",
    kind="voice",
    duration=12,
    private=False,
    lang="uk",
    recorded_at=datetime(2026, 12, 22, 13, 5, tzinfo=timezone(timedelta(hours=2))),
    settings=ChatSettings(languages=("uk", "de"), file_format="txt", timestamps=True),
)


async def test_jobs_come_back_oldest_first_with_their_settings(tmp_path):
    path = tmp_path / "data" / "timbre.db"
    second = replace(JOB, message_id=8, kind="audio", duration=None, lang=None, private=True)

    first_added = await JobStore(path).add(JOB)
    second_added = await JobStore(path).add(second)
    pending = await JobStore(path).pending()

    assert first_added.id is not None
    assert pending == [replace(JOB, id=first_added.id), replace(second, id=second_added.id)]
    assert pending == [first_added, second_added]
    assert pending[0].recorded_at.utcoffset() == timedelta(hours=2)


async def test_removed_job_is_gone(tmp_path):
    store = JobStore(tmp_path / "timbre.db")
    first = await store.add(JOB)
    second = await store.add(JOB)

    await store.remove(first.id)

    assert await store.pending() == [second]


@pytest.mark.parametrize(
    "broken",
    ["not json secret", "[]", "{}", '{"recorded_at": 5}', JOB.to_json().replace("chat_id", "secret")],
)
async def test_unreadable_row_is_dropped_without_blocking_the_rest(tmp_path, caplog, broken):
    path = tmp_path / "timbre.db"
    store = JobStore(path)
    first = await store.add(JOB)
    await storage.run(path, "INSERT INTO jobs (data) VALUES (?)", (broken,))
    last = await store.add(JOB)

    assert await store.pending() == [first, last]

    rows = await storage.run(path, "SELECT id FROM jobs ORDER BY id")
    assert [row["id"] for row in rows] == [first.id, last.id]
    assert [record.getMessage() for record in caplog.records] == [
        f"dropped unreadable job row {first.id + 1}"
    ]


async def test_attempts_are_stored(tmp_path):
    store = JobStore(tmp_path / "timbre.db")
    job = await store.add(JOB)

    await store.update(replace(job, attempts=2))

    assert await store.pending() == [replace(job, attempts=2)]


async def test_job_stored_without_attempts_loads_with_none(tmp_path):
    path = tmp_path / "timbre.db"
    data = json.loads(JOB.to_json())
    del data["attempts"]
    store = JobStore(path)
    await store.pending()
    await storage.run(path, "INSERT INTO jobs (data) VALUES (?)", (json.dumps(data),))

    [job] = await store.pending()

    assert job.attempts == 0
