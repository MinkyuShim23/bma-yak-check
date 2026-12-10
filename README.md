# yak-check (부모님 약 점검)

Be My Agent 2026 공모전 작품의 MCP Server.
약 이름 목록을 심평원 DUR 품목 목록(2026.6)과 대조해 고정 틀의 한국어 보고서를 돌려준다.

## 도구

`check_medications(medications: [{name, times}], age?) -> str`

- 점검: 병용금기, 노인주의(65세 이상 또는 나이 미입력), 연령금기(나이 입력 시), 같은 성분 중복.
- 같은 입력에는 항상 같은 글자를 돌려준다. 모델, 시각, 난수를 쓰지 않는다.
- DUR 목록에 없는 약은 "찾지 못함"으로 표시한다.

## 실행

```bash
uv sync
uv run pytest
uv run python -m yak_check.server   # http://localhost:8000/mcp (Streamable HTTP), /health
docker build -t yak-check . && docker run -p 8000:8000 yak-check
```

## 데이터

- 출처: 건강보험심사평가원 「의약품안전사용서비스(DUR) 의약품 목록」 2026.6, 공공데이터포털 15127983, 공공누리 제1유형(출처표시).
- `data/dur.sqlite` 는 `uv run python scripts/build_db.py <zip>` 으로 만든다. 원본 zip은 저장소에 넣지 않는다.
