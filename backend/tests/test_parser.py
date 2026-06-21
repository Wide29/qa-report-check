from app.services.parser import extract_summary


def test_extract_summary_parses_average_score_and_final_verdict():
    summary = "\n".join(
        [
            "# 审核摘要",
            "平均分：91.5",
            "最终结论：通过",
        ]
    )

    parsed = extract_summary(summary)

    assert parsed["score"] == 91.5
    assert parsed["verdict"] == "通过"


def test_extract_summary_parses_overall_evaluation_verdict():
    summary = "\n".join(
        [
            "# 审核摘要",
            "平均分：78",
            "总体评价：需修改",
        ]
    )

    parsed = extract_summary(summary)

    assert parsed["score"] == 78.0
    assert parsed["verdict"] == "需修改"


def test_extract_summary_returns_none_when_score_is_missing():
    summary = "\n".join(
        [
            "# 审核摘要",
            "本次未给出量化分数。",
            "总体评价：退回重做",
        ]
    )

    parsed = extract_summary(summary)

    assert parsed["score"] is None
    assert parsed["verdict"] == "退回重做"
