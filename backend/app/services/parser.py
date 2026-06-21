from __future__ import annotations

import re
from typing import Any


_SCORE_PATTERN = re.compile(
    r"平均分\s*[:：]?\s*([0-9]+(?:\.[0-9]+)?)",
    re.IGNORECASE,
)
_VERDICT_PATTERN = re.compile(
    r"(?:最终结论|总体评价)\s*[:：]?\s*(通过|需修改|退回重做)",
)


def extract_summary(summary_text: str) -> dict[str, Any]:
    score_match = _SCORE_PATTERN.search(summary_text)
    verdict_match = _VERDICT_PATTERN.search(summary_text)

    score = float(score_match.group(1)) if score_match else None
    verdict = verdict_match.group(1).strip() if verdict_match else None

    return {
        "score": score,
        "verdict": verdict,
    }
