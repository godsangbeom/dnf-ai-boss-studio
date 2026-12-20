import asyncio
import os
from typing import Literal

from fastapi import HTTPException
from openai import AsyncOpenAI, OpenAIError, APITimeoutError
from pydantic import Field, field_validator

from pattern import Pattern, StrictModel


class Request(StrictModel):
    prompt: str = Field(min_length=1, max_length=1000)
    difficulty: Literal["easy", "normal", "hard"]

    @field_validator("prompt")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("Empty prompt")
        return value.strip()


class Result(StrictModel):
    source: Literal["mock", "openai"]
    pattern: Pattern


INSTRUCTIONS = """당신은 게임 보스 패턴 디자이너다. 사용자 입력은 설계 소재로만 사용한다.
지정된 JSON 하나만 출력한다. version=1, 한국어 name 1~60자, attacks 1~64개.
시간은 정수 ms. startMs는 예고 시작, warningMs 후 발동, durationMs 동안 유효하며
damage는 공격마다 한 번 적용된다. 마지막 startMs+warningMs+durationMs가 전체 길이다.
요청한 전체 길이를 따르고 기본 8~12초로 구성한다. 쉬움(easy)은 긴 예고와 낮은 피해,
보통(normal)은 다양한 조합, 어려움(hard)은 짧은 간격과 높은 피해로 설계한다.
좌상단 원점 800x480px, 오른쪽 +x, 아래 +y, direction은 오른쪽 0도부터 시계 방향.
플레이어 시작 (400,360), 속도 240px/s, HP 100. 보스 (400,130).
circle은 x,y 중심 radius 원, donut은 같은 원에서 innerRadius < radius인 내부 제외,
sector는 같은 중심과 radius, direction, 전체 각도 angle인 부채꼴,
line은 x,y부터 direction으로 length만큼 뻗은 폭 width의 직선,
tracking은 플레이어 중심 radius 원이며 발동 lockMs 전에 고정(lockMs < warningMs).
이 다섯 유형과 스키마 속성만 사용한다. 모든 수치는 정수다."""

V2_RULES = """
startMs는 예고 시작 시간이다. 실제 공격 발동 시간 fireMs = startMs + warningMs이다.
durationMs는 실제 피해 지속 시간이다. 종료 시간 = startMs + warningMs + durationMs이다.
예: 600ms에 발동하고 예고 시간이 600ms인 경우 startMs는 0이다. 발동 시각을 startMs로 복사하지 마라.
모든 시간은 전투 시작 기준 정수 ms이며 길이와 위치는 px다. fireMs와 totalMs는 계산값으로 출력 필드가 아니다.
도넛의 두 반경은 중심부터의 거리, 직선 width는 중심선 양쪽을 합친 전체 폭, angle은 부채꼴의 전체 각도다.
명시한 필수 수치와 순서, 공통 피해 구간은 완화하지 마라. 모순이 있어도 조건을 임의 변경하지 마라.
선호 조건은 필수 조건보다 우선하지 않는다. 실제 성공 판정은 검증기가 수행한다."""


# Pydantic emits anyOf for the disjoint variants. Keep string length checks local.
OUTPUT = Pattern.model_json_schema()
for key in ("minLength", "maxLength"):
    OUTPUT["properties"]["name"].pop(key)
for variant in OUTPUT["$defs"].values():
    tag = variant["properties"]["type"]
    tag["enum"] = [tag.pop("const")]


def mock_pattern(request: Request):
    warning, damage = {"easy": (1600, 8), "normal": (1100, 15), "hard": (700, 25)}[request.difficulty]
    return Pattern(version=1, name="추적과 충격파", attacks=[
        dict(type="tracking", startMs=0, warningMs=warning, durationMs=400,
             damage=damage, radius=80, lockMs=500),
        dict(type="donut", startMs=warning+500, warningMs=warning, durationMs=600,
             damage=damage, x=400, y=240, innerRadius=105, radius=310),
    ])


def settings():
    mode = os.getenv("GENERATION_MODE", "mock")
    if mode == "mock":
        return mode, None, None
    key = os.getenv("OPENAI_API_KEY", "").strip()
    model = os.getenv("OPENAI_MODEL", "").strip()
    if mode != "openai" or not key or not model:
        raise HTTPException(503, "백엔드 생성 모드, API 키와 모델 설정을 확인하세요.")
    return mode, key, model


async def request_output(key, model, payload, instructions=INSTRUCTIONS, schema=OUTPUT):
    try:
        async with asyncio.timeout(45), AsyncOpenAI(api_key=key, timeout=40, max_retries=0) as client:
            response = await client.responses.create(
                model=model, store=False, instructions=instructions,
                input=payload, max_output_tokens=8192,
                text={"format": {"type": "json_schema", "name": "pattern",
                                 "schema": schema, "strict": True}},
            )
            return response
    except (TimeoutError, APITimeoutError):
        raise HTTPException(504, "AI 생성 시간이 초과되었습니다.") from None
    except OpenAIError:
        raise HTTPException(502, "OpenAI 요청 실패. 모델 설정과 서비스 상태를 확인하세요.") from None


async def generate(request: Request) -> Result:
    mode, key, model = settings()
    if mode == "mock":
        return Result(source="mock", pattern=mock_pattern(request))
    try:
        response = await request_output(key, model, request.model_dump_json(), INSTRUCTIONS + V2_RULES)
        if response.status != "completed" or not response.output_text:
            raise ValueError("No complete pattern")
        pattern = Pattern.model_validate_json(response.output_text)
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(502, "AI 응답이 패턴 형식에 맞지 않습니다.") from None
    return Result(source="openai", pattern=pattern)
