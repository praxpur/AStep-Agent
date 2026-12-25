from app.ability import combine_verified, estimate


def test_behavior_cannot_become_quality_without_verification():
    metrics = {"editor_code_share": .8, "review_completion_rate": 1, "counts": {"code_edit": 2}, "proposals": 3}
    stages = combine_verified({"assist": {"coding_effort": {"score": 100, "n": 3}}}, metrics)
    assert estimate(stages)["dimensions"]["implementation"]["current"] is None
    assert estimate(stages)["dimensions"]["review"]["current"] is None
    stages["assist"].update(repair_success={"score": 50, "n": 4}, review_quality={"score": 0, "n": 3})
    combined = combine_verified(stages, metrics)
    assert combined["assist"]["editor_contribution"] == {"score": 40, "n": 2}
    assert combined["assist"]["review_completion"] == {"score": 0, "n": 3}
    result = estimate(combined)["dimensions"]
    current = result["implementation"]["current"]
    assert current["coverage"] == 40
    assert current["indicators"]["editor_contribution"] == {"score": 40, "n": 2, "weight": 62.5, "contribution": 25}
    assert result["review"]["current"]["score"] == 0
