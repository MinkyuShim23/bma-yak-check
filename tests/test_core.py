from yak_check.core import MAX_REPORT, USAGE, check, find_products, normalize


def meds(*names):
    return [{"name": n, "times": []} for n in names]


def kinds(result):
    return [f["type"] for f in result["findings"]]


def test_normalize_units_and_parentheses():
    assert normalize("로슈바정 20밀리그램(로수바스타틴칼슘)_(20.8mg/1정)") == "로슈바정20mg"
    assert normalize("로슈바정20mg") == "로슈바정20mg"


def test_interaction_cyclosporine_rosuvastatin():
    r = check(meds("사이폴주", "로슈바정20mg"), 50)
    assert kinds(r) == ["병용금기"]
    assert "횡문근융해증" in r["findings"][0]["detail"]
    assert r["unmatched"] == []


def test_interaction_felodipine_itraconazole():
    r = check(meds("디크리핀서방정5밀리그램", "이트코나졸캡슐"), 50)
    assert kinds(r) == ["병용금기"]


def test_elderly_caution():
    r = check(meds("요시케어정5밀리그램"), 78)
    assert kinds(r) == ["노인주의"]
    assert kinds(check(meds("요시케어정5밀리그램"), 40)) == []
    assert kinds(check(meds("요시케어정5밀리그램"), None)) == ["노인주의"]


def test_age_limit_65_or_over():
    r = check(meds("명인아캄프로세이트정333mg"), 70)
    assert "연령금기" in kinds(r)
    assert "연령금기" not in kinds(check(meds("명인아캄프로세이트정333mg"), 40))


def test_duplicate_ingredient():
    r = check(meds("자낙스정0.25밀리그램", "자낙스정0.5밀리그램"), 50)
    assert kinds(r) == ["같은 성분 중복"]


def test_unknown_name_is_unmatched_not_safe():
    r = check(meds("가나다라정"), 70)
    assert r["unmatched"] == ["가나다라정"]
    assert r["findings"] == []
    assert "DUR 목록에서 찾지 못함" in r["report_markdown"]
    assert "안전하다는 뜻이 아닙니다" in r["report_markdown"]


def test_brand_without_strength_uses_all_strengths():
    r = check(meds("사이폴주", "로슈바정"), 50)
    assert kinds(r) == ["병용금기"]
    assert "함량에 따라 다를 수 있음" in r["report_markdown"]


def test_brand_prefix_does_not_match_other_brand():
    # 「사이폴」은 「사이폴주」만 가리킨다. 「사이폴-엔연질캡슐」은 다른 제품이다.
    assert [p.name.split("_(")[0] for p in find_products("사이폴")] == ["사이폴주(사이클로스포린)"]
    # 「리피토」는 「리피토정」만 가리킨다. 복합제 「리피토엠서방정」은 넣지 않는다.
    assert all(p.norm.startswith("리피토정") for p in find_products("리피토"))


def test_generic_name_with_one_ingredient_is_matched():
    r = check(meds("아스피린"), 78)
    assert r["unmatched"] == [] and kinds(r) == ["노인주의"]


def test_duplicate_across_brands():
    assert "같은 성분 중복" in kinds(check(meds("크레스토", "로슈바정20mg"), 50))


def test_empty_and_blank_input_returns_usage():
    assert check([], None)["report_markdown"] == USAGE
    assert check(meds("", "  "), 70)["report_markdown"] == USAGE


def test_single_drug_and_bad_age():
    r = check(meds("사이폴주"), 999)
    assert r["findings"] == []
    assert "나이 미입력" in r["report_markdown"]


def test_timetable_uses_only_given_times():
    r = check([{"name": "사이폴주", "times": ["아침 식후", "저녁"]}, {"name": "로슈바정20mg", "times": []}], 50)
    md = r["report_markdown"]
    assert "| 아침 | 사이폴주 |" in md and "| 저녁 | 사이폴주 |" in md
    assert "| 시간 미입력 | 로슈바정20mg |" in md
    assert "시간표를 만들지 않았습니다" in check(meds("사이폴주"), 50)["report_markdown"]


def test_same_name_twice_is_one_drug():
    r = check(meds("사이폴주", "사이폴 주"), 50)
    assert r["findings"] == []
    assert "입력한 약 1개" in r["report_markdown"]


NAMES = ["사이폴주", "로슈바정20mg", "디크리핀서방정5밀리그램", "이트코나졸캡슐", "요시케어정5밀리그램",
         "자낙스정0.25밀리그램", "자낙스정0.5밀리그램", "가나다라정", "스포라녹스캡슐", "경동아스피린장용정",
         "명인아캄프로세이트정333mg", "글로베린정", "달마돔정", "단자민정", "넥스베린정20mg"]


def test_ten_drugs_identical_twice_and_order_independent():
    a = check(meds(*NAMES[:10]), 78)["report_markdown"]
    b = check(meds(*NAMES[:10]), 78)["report_markdown"]
    c = check(meds(*reversed(NAMES[:10])), 78)["report_markdown"]
    assert a == b == c
    assert "입력한 약 10개" in a


def test_fifteen_drugs_checks_first_ten_and_says_so():
    md = check(meds(*NAMES), 78)["report_markdown"]
    assert "뒤의 5개는 점검하지 않았습니다" in md
    assert md == check(meds(*NAMES), 78)["report_markdown"]


def test_report_never_exceeds_tool_result_limit():
    times = ["아침 식후 30분", "점심", "저녁", "취침 전", "오후 3시 간식 뒤", "새벽"]
    worst = [{"name": n + "(아주 긴 설명이 붙은 이름입니다 테스트)", "times": times} for n in NAMES]
    for sample in (meds(*NAMES), worst, [{"name": "가" * 300, "times": ["나" * 300]}] * 3):
        assert len(check(sample, 78)["report_markdown"]) <= MAX_REPORT


def test_no_directive_wording():
    md = check(meds("사이폴주", "로슈바정20mg", "요시케어정5밀리그램"), 78)["report_markdown"]
    for word in ("중단하십시오", "중단하세요", "끊으세요", "복용하지 마"):
        assert word not in md
