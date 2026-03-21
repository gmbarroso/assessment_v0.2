from __future__ import annotations

import logging
from typing import Any


class PipelineLogger:
    def __init__(self, logger_name: str = "analytics_pipeline") -> None:
        self.logger = logging.getLogger(logger_name)

    def log_stage(self, event: str, request_id: str, stage: str, **kwargs: Any) -> None:
        payload: dict[str, Any] = {
            "event": event,
            "request_id": request_id,
            "stage": stage,
        }
        payload.update(kwargs)
        self.logger.info(payload)
