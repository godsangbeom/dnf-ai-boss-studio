import json
import re
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from generation import generate, settings
from agent import AgentRequest, events
from experiment_charts import CHARTS, V2_CHARTS
from validation import validate
from validation_config import MAX_BYTES, RULES, Resolution

load_dotenv(Path(__file__).with_name(".env"))

app = FastAPI(title="DNF AI Boss Studio")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.post("/api/generate")(generate)

RESULTS = Path(__file__).resolve().parents[1] / "experiments/results"


@app.get("/api/runtime")
def runtime():
    mode, _, model = settings()
    return {"mode": mode, "model": model}


@app.get("/api/experiments")
def experiment_summaries():
    summaries = []
    for path in RESULTS.glob("*/summary.json"):
        if path.resolve().parent.parent != RESULTS:
            continue
        summary = json.loads(path.read_text(encoding="utf8"))
        if any(section["n"] for section in summary["sections"]["all"].values()):
            summaries.append(summary)
    return sorted(summaries, key=lambda s: s["started"], reverse=True)


@app.get("/api/experiments/{run}/{chart}.svg")
def experiment_chart(run: str, chart: str):
    path = RESULTS/run/(chart+".svg")
    if (not re.fullmatch("[a-zA-Z0-9_-]{1,60}", run) or chart not in CHARTS + V2_CHARTS
            or path.resolve().parent.parent != RESULTS or not path.is_file()):
        raise HTTPException(404, "그래프를 찾을 수 없습니다.")
    return FileResponse(path, media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


@app.post("/api/generate-and-repair")
async def generate_and_repair(body: AgentRequest, request: Request):
    stream = events(body)
    first = await anext(stream)  # Resolve configuration errors before sending HTTP headers.
    if "application/x-ndjson" in request.headers.get("accept", ""):
        async def lines():
            yield json.dumps(first) + "\n"
            async for event in stream:
                yield json.dumps(event) + "\n"
        return StreamingResponse(lines(), media_type="application/x-ndjson",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
    async for event in stream:
        result = event
    return result


@app.post("/api/validate")
async def check_pattern(request: Request, difficulty: str = "normal",
                        gridPx: int = Resolution.grid_px, stepMs: int = Resolution.step_ms):
    if difficulty not in RULES or not 6 <= gridPx <= 48 or not 25 <= stepMs <= 400:
        raise HTTPException(422, "난이도, 격자(6~48px), 간격(25~400ms)을 확인하세요.")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "패턴은 32KiB 이하여야 합니다.")
        body.extend(chunk)
    try:
        raw = json.loads(body)
    except (ValueError, RecursionError):
        raw = None
    try:
        return await run_in_threadpool(validate, raw, difficulty, Resolution(gridPx, stepMs))
    except Exception:
        raise HTTPException(500, "검증 처리 중 오류가 발생했습니다.") from None


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    if request.url.path == "/api/validate":
        return JSONResponse(status_code=422, content={"detail": "검증 설정을 확인하세요."})
    return JSONResponse(status_code=422, content={"detail": "요구사항 1~1000자와 난이도를 확인하세요."})


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
