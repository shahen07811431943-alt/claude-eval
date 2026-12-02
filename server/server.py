import os
import json
import uuid
import uvicorn
from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse

SECRET = os.environ.get("SECRET", "")
state = {"pending": None, "result": None}

mcp = FastMCP("claude-evaluator")

@mcp.tool()
def get_pending_reply() -> str:
    """يعيد الرد الذي أرسله المستخدم من التطبيق وينتظر التقييم."""
    if not state["pending"]:
        return "لا يوجد رد بانتظار التقييم."
    return json.dumps(state["pending"], ensure_ascii=False)

@mcp.tool()
def publish_evaluation(request_id: str, accuracy: int, clarity: int, helpfulness: int, tone: int, summary: str) -> str:
    """يرسل نتيجة تقييمك إلى التطبيق. استخدم معرّف الرد من get_pending_reply."""
    p = state["pending"]
    if not p or p["id"] != request_id:
        return "المعرّف لا يطابق الرد الحالي."
    state["result"] = {"status": "done", "id": request_id, "accuracy": accuracy, "clarity": clarity, "helpfulness": helpfulness, "tone": tone, "summary": summary}
    return "تم إرسال التقييم إلى التطبيق."

async def submit(request: Request):
    data = await request.json()
    rid = uuid.uuid4().hex[:8]
    state["pending"] = {"id": rid, "reply": data.get("reply", ""), "question": data.get("question", "")}
    state["result"] = None
    return JSONResponse({"id": rid})

async def result(request: Request):
    return JSONResponse(state["result"] or {"status": "waiting"})

app = mcp.streamable_http_app()
app.add_route("/submit", submit, methods=["POST"])
app.add_route("/result", result, methods=["GET"])

class SecretPath:
    def __init__(self, inner, secret):
        self.inner = inner
        self.prefix = "/" + secret

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.inner(scope, receive, send)
            return
        path = scope["path"]
        if path == "/health":
            await PlainTextResponse("ok")(scope, receive, send)
            return
        if SECRET and (path == self.prefix or path.startswith(self.prefix + "/")):
            scope = dict(scope)
            scope["path"] = path[len(self.prefix):] or "/"
            await self.inner(scope, receive, send)
            return
        await PlainTextResponse("not found", status_code=404)(scope, receive, send)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "10000"))
    uvicorn.run(SecretPath(app, SECRET), host="0.0.0.0", port=port)
