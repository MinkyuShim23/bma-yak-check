#!/usr/bin/env bash
# MCP Server 연결 확인. 사용: scripts/smoke.sh <서버 주소> [x-api-key]
set -euo pipefail
URL="${1:-http://localhost:8000/mcp}"
KEY="${2:-}"
call() {
  curl -s -X POST "$URL" -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" \
    ${KEY:+-H "x-api-key: $KEY"} -d "$1"
}
call '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"smoke","version":"1"}}}' | cut -c1-200; echo
call '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | cut -c1-200; echo
BODY='{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"check_medications","arguments":{"medications":[{"name":"사이폴주","times":["아침"]},{"name":"로슈바정20mg","times":["저녁"]}],"age":78}}}'
A=$(call "$BODY"); B=$(call "$BODY")
[ "$A" = "$B" ] && echo "SAME: 두 번 호출 결과가 같음" || { echo "DIFF"; exit 1; }
echo "$A" | cut -c1-300
