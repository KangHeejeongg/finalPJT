from runtime.speech_to_sign.korean_to_gloss import project_gloss_tokens_to_runtime


def test_project_gloss_tokens_keeps_exact_matches():
    projected = project_gloss_tokens_to_runtime(
        ["은행", "계좌", "원하다"],
        db_glosses={"은행", "원하다"},
        projection_map={},
    )
    assert projected == ["은행", "원하다"]


def test_project_gloss_tokens_uses_projection_map():
    projected = project_gloss_tokens_to_runtime(
        ["주민등록증", "있다"],
        db_glosses={"신분증", "있다"},
        projection_map={"주민등록증": ["신분증"]},
    )
    assert projected == ["신분증", "있다"]


def test_project_gloss_tokens_ignores_invalid_projection():
    projected = project_gloss_tokens_to_runtime(
        ["계좌개설", "원하다"],
        db_glosses={"원하다"},
        projection_map={"계좌개설": ["계좌"]},
    )
    assert projected == ["원하다"]
