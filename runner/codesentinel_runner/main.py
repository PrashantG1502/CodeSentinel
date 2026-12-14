"""CLI entrypoint for the CodeSentinel local isolated runner."""

from __future__ import annotations

import argparse
import logging
import signal
from threading import Event
from typing import Sequence

from codesentinel_runner.config import RunnerConfigurationError, RunnerSettings
from codesentinel_runner.logging import configure_logging
from codesentinel_runner.worker import RunnerWorker

logger = logging.getLogger(__name__)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CodeSentinel polling worker once or continuously."""
    parser = argparse.ArgumentParser(
        description="CodeSentinel isolated local execution runner (Option A)"
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Poll once, execute at most one verification run, and exit.",
    )
    args = parser.parse_args(argv)

    settings = RunnerSettings()
    configure_logging(settings.log_level)

    try:
        settings.require_auth_token()
    except RunnerConfigurationError as exc:
        logger.error("%s", exc)
        return 2

    worker = RunnerWorker(settings)
    stop_event = Event()

    def _handle_signal(_signum: int, _frame: object) -> None:
        logger.info("Shutdown signal received; stopping runner worker.")
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)

    try:
        if args.once:
            worker.run_once()
        else:
            worker.run_forever(stop_event=stop_event)
    finally:
        worker.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
