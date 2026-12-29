"""Step 7, record: one line in the log for every request, also for one that failed.

The line holds what each step received and returned, its time and its cost. So a wrong answer can
be followed back to the step that made it wrong, and `monitor.py` can add the lines up.

When a visitor says that an answer is wrong, that is one more line, with the number of the answer.
"""

import logging

from evidence_engine.records import Report, Run

log = logging.getLogger("evidence_engine.request")
reports = logging.getLogger("evidence_engine.report")


def record(run: Run) -> None:
    level = logging.WARNING if run.problem else logging.INFO
    log.log(level, "request", extra={"run": run.model_dump(mode="json")})


def record_report(report: Report) -> None:
    reports.info("report", extra={"report": report.model_dump()})
