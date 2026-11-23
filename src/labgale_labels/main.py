"""Standalone editor or local LabelJob receiver."""

import argparse
import os
import sys


def main():
    parser = argparse.ArgumentParser(description="LabGale Labels")
    parser.add_argument("--job-stdin", action="store_true")
    args = parser.parse_args()
    job = None
    if args.job_stdin or os.environ.get("LABGALE_LABELS_JOB_STDIN") == "1":
        from .integration.transport import receive_job

        try:
            job = receive_job()
        except ValueError:
            raise SystemExit(2) from None
        # GUI/library diagnostics must not fill the launcher's handshake pipe.
        sys.stdout = open(os.devnull, "w")  # noqa: SIM115 -- process-lifetime GUI stream
    from .ui.app import run

    run(job=job)


if __name__ == "__main__":
    main()
