"""부모님 약 점검 MCP Server (Streamable HTTP)."""
import os

import uvicorn
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from yak_check.core import check, load

mcp = FastMCP(
    "yak-check",
    instructions="약 이름 목록을 심평원 DUR 목록(2026.6)과 대조해 고정 틀 보고서를 돌려준다.",
    host="0.0.0.0",
    port=int(os.environ.get("PORT", "8000")),
    stateless_http=True,
    json_response=True,
)


class Medication(BaseModel):
    name: str = Field(description="약 봉투나 처방전에 적힌 제품 이름. 예: 로슈바정20mg")
    times: list[str] = Field(default_factory=list, description="사용자가 적은 복용 시간. 예: 아침, 저녁, 취침 전. 적지 않았으면 빈 목록")


@mcp.tool()
def check_medications(medications: list[Medication], age: int | None = None) -> str:
    """약 목록을 DUR 목록과 대조한다. 병용금기, 노인주의, 연령금기, 같은 성분 중복을 찾는다.

    돌려주는 값은 완성된 한국어 Markdown 보고서다. 글자 그대로 사용자에게 보여 준다.
    약 이름이 하나도 없으면 빈 목록으로 부른다. 그러면 사용법 안내문을 돌려준다.
    age 는 복용하는 사람의 만 나이. 사용자가 적지 않았으면 넣지 않는다.
    """
    return check([m.model_dump() for m in medications], age)["report_markdown"]


@mcp.custom_route("/health", methods=["GET"])
async def health(request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "products": len(load().products)})


def build_app():
    """MCP 요청을 /mcp 와 / 두 경로에서 받는다. 프록시가 어느 경로로 넘겨도 동작한다."""
    app = mcp.streamable_http_app()
    endpoint = next(r.endpoint for r in app.routes if getattr(r, "path", None) == "/mcp")
    app.router.routes.append(Route("/", endpoint=endpoint))
    return app


def main() -> None:
    load()
    uvicorn.run(build_app(), host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))


if __name__ == "__main__":
    main()
