from dataclasses import dataclass
from typing import NamedTuple

from timbre.chat.outgoing import DONE, FAILED
from timbre.jobs.job import Job
from timbre.texts import text


@dataclass(frozen=True)
class Sent:
    pass


@dataclass(frozen=True)
class Refused:
    reason: str


@dataclass(frozen=True)
class Gone:
    pass


@dataclass(frozen=True)
class Failed:
    pass


Outcome = Sent | Refused | Gone | Failed


class Feedback(NamedTuple):
    reaction: str | None
    text: str | None


def feedback(outcome: Outcome, job: Job) -> Feedback:
    match outcome:
        case Sent():
            return Feedback(DONE, None)
        case Refused(reason):
            return _shrug(job, reason)
        case Failed():
            return _shrug(job, "error")
        case Gone():
            return Feedback(None, None)


def _shrug(job: Job, reason: str) -> Feedback:
    return Feedback(FAILED, text(reason, job.lang) if job.private else None)
