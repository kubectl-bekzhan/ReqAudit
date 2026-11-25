"""LLM client. Stub until Task 6."""
from reqaudit.models import Usage


class BudgetExceeded(Exception):
    pass


class LLMFailure(Exception):
    def __init__(self, stage: str, reason: str):
        super().__init__(f"{stage}: {reason}")
        self.stage, self.reason = stage, reason


class LLM:
    def __init__(self, profile: str, *, max_cost: float | None = None, concurrency: int = 6):
        self.profile, self.max_cost = profile, max_cost
        self.usage: list[Usage] = []
        self.trace_path = None

    def models(self) -> dict[str, str]:
        return {}
