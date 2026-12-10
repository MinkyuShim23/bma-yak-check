"""약 이름 대조, DUR 점검 4종, 고정 틀 보고서.

같은 입력에는 항상 같은 글자가 나온다. 모델 호출, 시각, 난수는 쓰지 않는다.
"""
from __future__ import annotations

import os
import re
import sqlite3
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import combinations
from pathlib import Path

DB_PATH = Path(os.environ.get("YAK_DB", Path(__file__).resolve().parents[2] / "data" / "dur.sqlite"))
# 빌더의 도구 결과 한도(약 2,000자)에 맞춘다. 보고서는 항상 MAX_REPORT 자 이하다.
MAX_MEDS = 10
MAX_ROWS = 6
MAX_QUESTIONS = 4
MAX_DETAIL = 60
MAX_REPORT = 1900
SOURCE = "건강보험심사평가원 「의약품안전사용서비스(DUR) 의약품 목록」 2026년 6월 기준"

# 이름 뒤에 이 말이나 숫자가 오면 같은 제품의 제형·함량 표기로 본다.
FORM_TOKENS = (
    "정", "캡슐", "캅셀", "주", "시럽", "액", "과립", "크림", "연고", "겔", "산",
    "서방", "장용", "연질", "경질", "구강", "츄어블", "필름", "건조", "내복", "현탁",
    "점안", "이알", "에스알", "씨알", "엑스알", "오디", "패취", "패치", "좌제", "세립",
)
UNITS = (
    ("마이크로그램", "mcg"), ("마이크로그람", "mcg"), ("밀리그램", "mg"), ("밀리그람", "mg"),
    ("미리그람", "mg"), ("미리그램", "mg"), ("밀리리터", "ml"), ("그램", "g"), ("그람", "g"),
)
SLOTS = ("아침", "점심", "저녁", "취침 전")


def normalize(name: str) -> str:
    """제품 이름 비교용 글자열. 괄호 안, 포장 표기(_ 뒤), 공백·기호를 지우고 단위를 통일한다."""
    s = unicodedata.normalize("NFKC", name).lower().split("_(")[0]
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"\([^()]*\)", "", s)
    for ko, en in UNITS:
        s = s.replace(ko, en)
    return re.sub(r"[^0-9a-z가-힣./]", "", s)


@dataclass(frozen=True)
class Product:
    code: str
    name: str
    norm: str
    ingredient: str
    ingredient_code: str


@dataclass
class Data:
    products: list[Product]
    interactions: dict[tuple[str, str], str]
    elderly: dict[str, list[str]]
    age_limits: dict[str, list[tuple[int, str, str, str]]]


@lru_cache(maxsize=1)
def load() -> Data:
    db = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    products = [Product(*r) for r in db.execute("SELECT * FROM products ORDER BY product_code")]
    interactions = {(a, b): d for a, b, d in db.execute("SELECT * FROM interactions")}
    elderly: dict[str, list[str]] = {}
    for code, detail in db.execute("SELECT * FROM elderly ORDER BY ingredient_code, detail"):
        elderly.setdefault(code, []).append(detail)
    age_limits: dict[str, list[tuple[int, str, str, str]]] = {}
    for code, *rule in db.execute("SELECT * FROM age_limits ORDER BY ingredient_code, age, unit, cond, detail"):
        age_limits.setdefault(code, []).append(tuple(rule))
    db.close()
    return Data(products, interactions, elderly, age_limits)


@dataclass
class Med:
    query: str
    times: list[str] = field(default_factory=list)
    status: str = "unmatched"  # matched | ambiguous | unmatched
    products: list[Product] = field(default_factory=list)

    @property
    def codes(self) -> list[str]:
        return sorted({p.ingredient_code for p in self.products})

    @property
    def ingredient_keys(self) -> set[str]:
        return {p.ingredient_code[:4] for p in self.products} | {_ingredient_key(p.ingredient) for p in self.products}

    @property
    def sort_key(self) -> str:
        return self.products[0].code if self.products else "~" + self.query


def _ingredient_key(ingredient: str) -> str:
    """성분명 비교용 글자열. 괄호 안과 함량 표기를 지운다. 예: 'diazepam   10mg(5mg/mL)' -> 'diazepam'"""
    s = re.sub(r"\([^()]*\)", "", ingredient.lower())
    return " ".join(re.split(r"\s{2,}", s.strip())[0].split())


def _tail_ok(tail: str) -> bool:
    return tail == "" or tail[0].isdigit() or tail.startswith(FORM_TOKENS)


def find_products(query: str) -> list[Product]:
    """1) 완전 일치 2) 앞부분 일치 3) 포함. 먼저 걸린 단계의 후보만 돌려준다 (제품코드 순)."""
    q = normalize(query)
    if len(q) < 2:
        return []
    products = load().products
    exact = [p for p in products if p.norm == q]
    if exact:
        return exact
    prefix = [p for p in products if p.norm.startswith(q) and _tail_ok(p.norm[len(q):])]
    if prefix:
        return prefix
    return [p for p in products if 0 < p.norm.find(q) and _tail_ok(p.norm[p.norm.find(q) + len(q):])]


def match(query: str, times: list[str]) -> Med:
    med = Med(query=query, times=times)
    found = find_products(query)
    if found:
        med.products = found
        # 후보의 주성분(성분코드 앞 4자리 또는 성분명)이 모두 같을 때만 대조한다. 다르면 이름을 다시 묻는다.
        same = len({p.ingredient_code[:4] for p in found}) == 1 or len({_ingredient_key(p.ingredient) for p in found}) == 1
        med.status = "matched" if same else "ambiguous"
    return med


def _slot(text: str) -> str:
    t = str(text).strip()
    for key, slot in (("아침", "아침"), ("점심", "점심"), ("저녁", "저녁"), ("취침", "취침 전"),
                      ("자기전", "취침 전"), ("자기 전", "취침 전"), ("밤", "취침 전")):
        if key in t:
            return slot
    return t


def _age_hit(age: int, limit: int, unit: str, cond: str) -> bool:
    years = {"세": limit, "개월": limit / 12, "주": limit / 52}[unit]
    return {"미만": age < years, "이하": age <= years, "이상": age >= years, "초과": age > years}[cond]


def _cut(details: list[str], limit: int = 3) -> str:
    uniq = sorted(set(details))
    text = " / ".join(uniq[:limit])
    return text + (f" (외 {len(uniq) - limit}건)" if len(uniq) > limit else "")


def check(medications: list[dict], age: int | None = None) -> dict:
    """약 목록을 DUR 목록과 대조한다. report_markdown, findings, unmatched 를 돌려준다."""
    if age is not None and not 0 <= age <= 120:
        age = None
    seen: dict[str, Med] = {}
    skipped = 0
    for item in medications:
        name = str(item.get("name", "")).strip()
        key = normalize(name)
        if not key:
            continue
        times = [_slot(t) for t in item.get("times") or [] if str(t).strip()]
        if key in seen:
            seen[key].times += [t for t in times if t not in seen[key].times]
        elif len(seen) < MAX_MEDS:
            seen[key] = match(name, list(dict.fromkeys(times)))
        else:
            skipped += 1
    meds = sorted(seen.values(), key=lambda m: (m.sort_key, m.query))
    if not meds:
        return {"report_markdown": USAGE, "findings": [], "unmatched": []}

    data = load()
    matched = [m for m in meds if m.status == "matched"]
    findings: list[dict] = []

    for a, b in combinations(matched, 2):
        details = []
        for ca in a.codes:
            for cb in b.codes:
                hit = data.interactions.get(tuple(sorted((ca, cb))))
                if hit:
                    details.append(hit)
        if details:
            findings.append({
                "type": "병용금기", "drugs": [a.query, b.query], "detail": _cut(details),
                "question": f"「{_cell(a.query, 24)}」, 「{_cell(b.query, 24)}」: DUR 병용금기 목록에 있는 조합입니다. 함께 복용해도 됩니까?",
            })
    if age is None or age >= 65:
        for m in matched:
            details = [d for c in m.codes for d in data.elderly.get(c, [])]
            if details:
                findings.append({
                    "type": "노인주의", "drugs": [m.query], "detail": _cut(details),
                    "question": f"「{_cell(m.query, 24)}」: DUR 노인주의 약입니다. 지금 용량과 복용 기간이 맞습니까?",
                })
    if age is not None:
        for m in matched:
            details = [d for c in m.codes for (lim, unit, cond, d) in data.age_limits.get(c, [])
                       if _age_hit(age, lim, unit, cond)]
            if details:
                findings.append({
                    "type": "연령금기", "drugs": [m.query], "detail": _cut(details),
                    "question": f"「{_cell(m.query, 24)}」: DUR 연령금기 목록에 있습니다. {age}세가 복용해도 됩니까?",
                })
    for a, b in combinations(matched, 2):
        if a.ingredient_keys & b.ingredient_keys:
            ingredient = _ingredient_key(a.products[0].ingredient)
            findings.append({
                "type": "같은 성분 중복", "drugs": [a.query, b.query], "detail": f"두 약의 성분이 같습니다: {ingredient}",
                "question": f"「{_cell(a.query, 24)}」, 「{_cell(b.query, 24)}」: 같은 성분입니다. 둘 다 복용해야 합니까?",
            })

    unmatched = [m.query for m in meds if m.status == "unmatched"]
    return {"report_markdown": render(meds, findings, age, skipped), "findings": findings, "unmatched": unmatched}


def _cell(text: str, limit: int = 40) -> str:
    s = " ".join(text.replace("|", "/").split())
    return s if len(s) <= limit else s[:limit - 1] + "…"


def render(meds: list[Med], findings: list[dict], age: int | None, skipped: int = 0) -> str:
    """길이 한도(MAX_REPORT)를 넘으면 정해진 순서로 줄인다: 시간표 생략 -> 표 줄이기."""
    report = ""
    for level in (0, 1, 2):
        report = _render(meds, findings, age, skipped, level)
        if len(report) <= MAX_REPORT:
            return report
    return report[:MAX_REPORT - 1] + "…"


def _render(meds: list[Med], findings: list[dict], age: int | None, skipped: int, level: int) -> str:
    rows = MAX_ROWS if level < 2 else 3
    max_q = MAX_QUESTIONS if level < 2 else 2
    detail = 150 if level == 0 and len(findings) <= 3 else MAX_DETAIL
    matched = [m for m in meds if m.status == "matched"]
    if age is not None:
        age_line = f"나이 {age}세 기준."
    else:
        age_line = "나이 미입력: 노인주의는 65세 이상 기준, 연령금기는 점검하지 않음."
    if skipped:
        age_line += f" 약은 한 번에 {MAX_MEDS}개까지 점검합니다. 뒤의 {skipped}개는 점검하지 않았습니다."
    out = [
        "# 부모님 약 점검 결과", "",
        f"**요약**: 입력한 약 {len(meds)}개 중 {len(matched)}개를 DUR 목록에서 찾았습니다. "
        f"확인이 필요한 항목은 {len(findings)}건입니다. {age_line}", "",
        "## 1. 확인이 필요한 항목", "",
    ]
    if findings:
        out += ["| 구분 | 해당 약 | DUR 상세정보 |", "| --- | --- | --- |"]
        out += [f"| {f['type']} | {_cell(' + '.join(_cell(d, 24) for d in f['drugs']), 50)} | {_cell(f['detail'], detail)} |"
                for f in findings[:rows]]
        if len(findings) > rows:
            out += ["", f"표에 넣지 못한 항목이 {len(findings) - rows}건 더 있습니다. 약을 나누어 다시 점검하십시오."]
    else:
        out.append("해당 항목을 찾지 못했습니다. 이 결과는 약이 안전하다는 뜻이 아닙니다.")
    out += ["", "## 2. 입력한 약과 대조 결과", "", "| 입력한 이름 | 대조 결과 | DUR 목록의 제품 (성분) |", "| --- | --- | --- |"]
    listed = meds if level < 2 else [m for m in meds if m.status != "matched"]
    for m in listed:
        if m.status == "matched":
            first = m.products[0]
            label = "찾음" if len(m.products) == 1 else f"찾음 ({len(m.products)}개 제품, 함량에 따라 다를 수 있음)"
            target = f"{_cell(normalize(first.name), 22)} ({_cell(_ingredient_key(first.ingredient), 22)})"
        elif m.status == "ambiguous":
            label = "성분이 다른 제품이 여러 개 (점검하지 않음)"
            target = ", ".join(_cell(normalize(p.name), 22) for p in m.products[:2])
        else:
            label = "DUR 목록에서 찾지 못함 (점검하지 않음)"
            target = "-"
        out.append(f"| {_cell(m.query, 24)} | {label} | {target} |")
    if level == 2 and matched:
        out.append(f"| (찾은 약 {len(matched)}개) | 찾음 | 길이 제한으로 생략 |")
    out += ["", "## 3. 복약 시간표", ""]
    slots = [s for s in SLOTS if any(s in m.times for m in meds)]
    slots += sorted({t for m in meds for t in m.times} - set(SLOTS))
    if slots and level == 0:
        out += ["| 시간 | 약 |", "| --- | --- |"]
        out += [f"| {_cell(s, 12)} | {_cell(', '.join(m.query for m in meds if s in m.times), 120)} |" for s in slots[:6]]
        missing = [m.query for m in meds if not m.times]
        if missing:
            out.append(f"| 시간 미입력 | {_cell(', '.join(missing), 120)} |")
    elif slots:
        out.append("결과가 길어 시간표를 생략했습니다. 약을 나누어 다시 점검하십시오.")
    else:
        out.append("복용 시간을 적지 않아 시간표를 만들지 않았습니다.")
    out += ["", "## 4. 약사에게 물을 질문", ""]
    questions = [f["question"] for f in findings]
    questions += [f"「{_cell(m.query, 24)}」: 정확한 제품 이름과 함량은 무엇입니까?" for m in meds if m.status == "ambiguous"]
    questions += [f"「{_cell(m.query, 24)}」: DUR 목록에서 찾지 못했습니다. 다른 약과 함께 복용해도 됩니까?"
                  for m in meds if m.status == "unmatched"]
    if not questions:
        questions = ["지금 복용하는 약 전체를 함께 복용해도 됩니까?"]
    out += [f"{i}. {q}" for i, q in enumerate(questions[:max_q], 1)]
    if len(questions) > max_q:
        out.append(f"{max_q + 1}. 나머지 항목 {len(questions) - max_q}건도 함께 확인해 주십시오.")
    out += [
        "", "## 5. 출처와 기준", "",
        f"- 출처: {SOURCE} (공공누리 제1유형).",
        "- 점검 범위: 병용금기, 노인주의, 연령금기, 같은 성분 중복. DUR 목록에 없는 약은 점검하지 못합니다.",
        "", "> 이 결과는 공개된 DUR 목록과 대조한 정보입니다. 의사·약사의 판단을 대신하지 않습니다. "
        "복용에 관한 결정은 의사·약사와 상의한 뒤에 하십시오.",
    ]
    return "\n".join(out)


USAGE = """# 부모님 약 점검 사용법

약 이름을 찾지 못했습니다. 아래 형식으로 다시 입력하십시오.

1. 약 봉투나 처방전에 적힌 제품 이름을 한 줄에 하나씩 적습니다.
2. 복용 시간을 알면 이름 옆에 적습니다 (아침, 점심, 저녁, 취침 전).
3. 복용하는 분의 나이를 적습니다.

입력 예시:

    78세 어머니
    사이폴주 아침
    로슈바정20mg 저녁
    요시케어정5밀리그램 아침

점검 범위: 병용금기, 노인주의, 연령금기, 같은 성분 중복.
출처: """ + SOURCE + "."
