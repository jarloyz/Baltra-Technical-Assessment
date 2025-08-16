import logging
import os
from logging.handlers import RotatingFileHandler


def setup_logging(service: str) -> None:
    os.makedirs("/logs", exist_ok=True)
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()

    logger = logging.getLogger()
    logger.setLevel(log_level)

    # Clear default handlers to avoid duplicates on reloads
    for h in list(logger.handlers):
        logger.removeHandler(h)

    formatter = logging.Formatter(
        fmt="%(asctime)s %(levelname)s %(name)s [%(process)d] %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )

    # Console handler (stdout)
    sh = logging.StreamHandler()
    sh.setLevel(log_level)
    sh.setFormatter(formatter)
    logger.addHandler(sh)

    # File handler with rotation
    logfile = f"/logs/{service}.log"
    fh = RotatingFileHandler(logfile, maxBytes=2 * 1024 * 1024, backupCount=3)
    fh.setLevel(log_level)
    fh.setFormatter(formatter)
    logger.addHandler(fh)

    # Reduce verbosity of noisy libs
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("uvicorn").setLevel(logging.INFO)
    logging.getLogger("apscheduler").setLevel(logging.INFO)

