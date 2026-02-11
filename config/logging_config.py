"""Logging configuration: console + daily rotating log files."""

import logging
import os
from logging.handlers import TimedRotatingFileHandler


def setup_logging(level=logging.INFO, log_dir="logs"):
    """Configure root logger with console and file handlers."""
    os.makedirs(log_dir, exist_ok=True)

    root = logging.getLogger()
    root.setLevel(level)

    # Avoid duplicate handlers on repeated calls
    if root.handlers:
        return

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler
    console = logging.StreamHandler()
    console.setLevel(level)
    console.setFormatter(fmt)
    root.addHandler(console)

    # Daily rotating file handler
    logfile = os.path.join(log_dir, "bot.log")
    file_handler = TimedRotatingFileHandler(
        logfile, when="midnight", backupCount=30
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)

    logging.info("Logging initialized — writing to %s", logfile)
