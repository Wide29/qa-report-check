from __future__ import annotations


class QueueManager:
    def __init__(self, *, max_workers: int = 1) -> None:
        self.max_workers = max(1, int(max_workers))
        self.pending_count = 0
        self.active_count = 0
        self.submitted_count = 0

    def describe(self) -> dict[str, int]:
        return {
            "max_workers": self.max_workers,
            "pending_count": self.pending_count,
            "active_count": self.active_count,
            "submitted_count": self.submitted_count,
        }
