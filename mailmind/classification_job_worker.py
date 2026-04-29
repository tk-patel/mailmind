"""Subprocess entrypoint: ``python -m mailmind.classification_job_worker <job_id>``.

Started by the CLI or API after enqueueing a classification job.
"""

from __future__ import annotations

import sys

from mailmind.core.database import init_db
from mailmind.services.classification_pipeline import execute_classification_job


def main() -> None:
    init_db()
    if len(sys.argv) < 2:
        sys.stderr.write("usage: python -m mailmind.classification_job_worker <job_id>\n")
        sys.exit(2)
    job_id = int(sys.argv[1])
    execute_classification_job(job_id, interactive=False)


if __name__ == "__main__":
    main()
