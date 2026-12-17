import json
import logging
from datetime import datetime, timezone

logger = logging.getLogger("logistics.agent")
logger.setLevel(logging.INFO)

if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)

logger.propagate = False


def log_event(event: str, **fields):
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "service": "logistics-agent",
        "event": event,
        **fields,
    }

    logger.info(json.dumps(payload, default=str))
