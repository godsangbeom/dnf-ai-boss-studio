"""Bounded generation, validation and repair. Events are emitted at real transitions."""
import asyncio
import json
from copy import deepcopy
from time import perf_counter
from typing import Literal

from fastapi import HTTPException
from pydantic import ValidationError

from generation import INSTRUCTIONS, V2_RULES, Request, request_output, settings
from constraints import extract, check, conflict
from candidates import search, stagnates
from pattern import Pattern
from repair import (REPAIR_INSTRUCTIONS, REPAIR_SCHEMA, diff, feedback, intent,
                    mock_initial, mock_repair, wants_tracking)
from validation import validate

MAX_REPAIRS = 3
TOTAL_SECONDS = 120


class AgentRequest(Request):
    mode: Literal["simple", "agent"] = "agent"
    strategy: Literal["v1", "v2"] = "v1"


async def propose(request, config, current, attempts, row, *, blind=False):
    source, key, model = config
    repair = bool(attempts)
    if source == "mock":
        if repair:
            if request.strategy == "v2" and not blind:
                best = attempts[-1].get("search", {}).get("best", [])
                if best and best[0]["status"] == "PASS":
                    return best[0]["pattern"], "검증된 최소 변경 후보를 선택했습니다."
            if blind:
                candidate = deepcopy(current)
                for attack in candidate["attacks"]:
                    if "radius" in attack:
                        attack["radius"] = max(1, int(attack["radius"] * 0.75))
                return candidate, "모의 재시도. 반경을 일괄 축소했습니다."
            return mock_repair(current, attempts[-1]["validation"])
        return mock_initial(request), None
    if repair:
        if blind:
            payload = json.dumps(dict(prompt=request.prompt, difficulty=request.difficulty,
                                      original=attempts[0]["after"], pattern=current,
                                      previous=[a["after"] for a in attempts[1:]]), ensure_ascii=False)
            instructions = REPAIR_INSTRUCTIONS.replace(
                "검증 issues의 코드, 1부터 시작하는 공격 ID, 발생 시각과 제안, 안전 및 도달 비율을 확인한다.",
                "직전 패턴이 검증을 통과하지 못했다. 직접 판단해 수정한다.")
        else:
            payload, instructions = feedback(request, current, attempts), REPAIR_INSTRUCTIONS
        if request.strategy == "v2":
            data = json.loads(payload)
            data["constraints"] = extract(request.prompt)
            instructions += V2_RULES
            if not blind:
                data["checks"] = [a.get("requirements") for a in attempts]
                data["search"] = next((a["search"] for a in reversed(attempts)
                                       if "search" in a and a["after"] == current), None)
                data["stagnant"] = attempts[-1].get("stagnant", False)
                instructions += """
search.best는 실제 검증한 후보와 변경 효과다. PASS 후보가 있으면 첫 후보의 pattern을 우선 채택한다.
필수 조건 불일치는 지정한 값으로 복구한다. 정체 시 동일한 미세 조정 대신 다른 자유 속성을 바꾼다."""
            payload = json.dumps(data, ensure_ascii=False)
        response = await request_output(key, model, payload, instructions, REPAIR_SCHEMA)
    else:
        data = request.model_dump(exclude={"mode","strategy"})
        if request.strategy == "v2":
            data["constraints"] = extract(request.prompt)
        instructions = INSTRUCTIONS + (V2_RULES if request.strategy == "v2" else "")
        response = await request_output(key, model, json.dumps(data, ensure_ascii=False), instructions)
    usage = getattr(response, "usage", None)
    if usage is not None:
        row["tokens"] = {k: getattr(usage, k, None) for k in ("input_tokens", "output_tokens", "total_tokens")}
    if response.status != "completed" or not response.output_text:
        raise HTTPException(502, "INCOMPLETE")
    try:
        data = json.loads(response.output_text)
        json.dumps(data, allow_nan=False, ensure_ascii=False).encode("utf-8")
    except (ValueError, RecursionError):
        return None, None
    if not repair:
        return data, None
    if not isinstance(data, dict) or not isinstance(data.get("explanation"), str):
        return None, None
    return data.get("pattern"), data["explanation"]


def evaluate(candidate, difficulty, original):
    report = validate(candidate, difficulty)
    try:
        pattern = Pattern.model_validate(candidate).model_dump()
    except ValidationError:
        return report, None, None
    return report, pattern, intent(original, pattern) if original else None


def elapsed(start):
    return round((perf_counter()-start)*1000, 2)


async def events(request: AgentRequest, *, history=(), blind=False, experiment=False):
    prior = history[-1]["cumulativeMs"]/1000 if history else 0
    start = perf_counter() - prior
    deadline = asyncio.get_running_loop().time() + TOTAL_SECONDS - prior
    config = settings()
    source = config[0]
    attempts, seen = [], set()
    original = current = final = None
    spec = extract(request.prompt) if request.strategy == "v2" else None
    proof = conflict(spec) if spec else None
    row = None
    state, reason = "ERROR", "INTERNAL"
    status = None
    try:
        for number in range(1 + (MAX_REPAIRS if request.mode == "agent" else 0)):
            state = "REPAIRING" if number else "GENERATING"
            row = dict(attempt=number, stage=state, source=source, before=current, after=None,
                       validation=None, changes=[], explanation=None, intent=None, rejection=None,
                       llmMs=None, tokens=None, validationMs=None, cumulativeMs=None)
            if number < len(history):
                row = deepcopy(history[number])
                candidate, report, comparison = row["after"], row["validation"], row["intent"]
                valid = None if row["rejection"] in ("SCHEMA", "INVALID_JSON") else candidate
            else:
                yield dict(state=state, attempt=number, source=source)
                call_start = perf_counter()
                try:
                    async with asyncio.timeout_at(deadline):
                        candidate, explanation = await propose(request, config, current, attempts, row, blind=blind)
                finally:
                    if source == "openai":
                        row["llmMs"] = elapsed(call_start)
                row.update(after=candidate, explanation=explanation, changes=diff(current, candidate))
                yield dict(state="VALIDATING", attempt=number, source=source)
                async with asyncio.timeout_at(deadline):
                    report, valid, comparison = await asyncio.to_thread(
                        evaluate, candidate, request.difficulty, original or final)
                row.update(validation=report, validationMs=report["elapsedMs"], intent=comparison,
                           cumulativeMs=elapsed(start))
            attempts.append(row)
            if not number:
                original = valid
            status = report["status"]
            if valid is None:
                row["rejection"] = "INVALID_JSON" if candidate is None else "SCHEMA"
            elif comparison and not comparison["preserved"]:
                row["rejection"] = "INTENT"
            elif wants_tracking(request.prompt) and not any(a["type"] == "tracking" for a in valid["attacks"]):
                row["rejection"] = "TRACKING_REQUIRED"
            if spec and valid:
                requirement = row["requirements"] = check(spec, valid)
                if requirement["status"] != "PASS":
                    row["rejection"] = "UNCERTAIN" if requirement["status"]=="UNKNOWN" else "REQUIREMENTS"
                if number:
                    previous = attempts[-2]
                    row["stagnant"] = (requirement == previous.get("requirements") and
                                       stagnates(previous["validation"], report,
                                                 diff(previous["after"], candidate)))
            if row["rejection"] in ("TRACKING_REQUIRED", "UNCERTAIN"):
                status = "UNKNOWN"
            elif row["rejection"]:
                status = "FAIL"
            else:
                final = valid
            if proof:
                status = "FAIL"
            row["status"] = status
            if number >= len(history):
                event = dict(state="VALIDATED", attempt=number, status=status, source=source)
                if experiment:
                    event["row"] = row
                yield event
            if proof:
                state = reason = "CONSTRAINT_CONFLICT"
                break
            if row["rejection"] == "UNCERTAIN":
                state, reason = "UNKNOWN", "UNCERTAIN"
                break
            if row["rejection"] == "TRACKING_REQUIRED":
                state, reason = "UNKNOWN", "TRACKING_REQUIRED"
                break
            if valid and any(a["type"] == "tracking" for a in valid["attacks"]):
                if not row["rejection"]:
                    state, reason = ("UNKNOWN" if status == "UNKNOWN" else "FAILED"), "TRACKING"
                    break
            if status == "PASS":
                state, reason = "SUCCESS", "PASS"
                break
            if status == "UNKNOWN":
                state, reason = "UNKNOWN", "UNVERIFIED"
                break
            if candidate is not None:
                signature = json.dumps(candidate.get("attacks", candidate) if isinstance(candidate, dict)
                                       else candidate, sort_keys=True)
                if signature in seen:
                    state, reason = "FAILED", "DUPLICATE"
                    break
                seen.add(signature)
            if request.mode == "simple":
                state, reason = "FAILED", "SIMPLE_ONLY"
                break
            if row.get("stagnant") and attempts[-2].get("stagnant"):
                state, reason = "FAILED", "STAGNATION"
                break
            if number == MAX_REPAIRS:
                state, reason = "FAILED", "REPAIR_LIMIT"
                if spec and not blind and any("search" in a for a in attempts) and not any(
                        a.get("search", {}).get("passed") for a in attempts):
                    state = reason = "NO_FEASIBLE_CANDIDATE"
                break
            current = final if final is not None else candidate
            if spec and not blind and valid and current == valid and number+1 >= len(history):
                yield dict(state="SEARCHING", attempt=number, source=source)
                async with asyncio.timeout_at(deadline):
                    row["search"] = await asyncio.to_thread(
                        search, valid, report, spec, request.difficulty, original)
                row["cumulativeMsWithSearch"] = elapsed(start)
    except Exception as exc:
        state, status = "ERROR", None
        if isinstance(exc, TimeoutError):
            reason = "TOTAL_TIMEOUT"
        elif isinstance(exc, HTTPException):
            reason = "API_TIMEOUT" if exc.status_code == 504 else (
                "INCOMPLETE" if exc.detail == "INCOMPLETE" else "API_ERROR")
        else:
            reason = "INTERNAL"
        if row is not None and row["cumulativeMs"] is None:
            row.update(cumulativeMs=elapsed(start), rejection=reason, status="ERROR")
            attempts.append(row)
    yield dict(state=state, reason=reason, status=status, source=source, mode=request.mode,
               strategy=request.strategy, constraints=spec, conflict=proof,
               baseline=baseline(attempts[0]),
               difficulty=request.difficulty, model=config[2], initial=original, final=final,
               generationCount=1, repairCount=len(attempts)-1,
               llmCalls=len(attempts) if source == "openai" else 0,
               elapsedMs=elapsed(start), attempts=attempts)


def baseline(first):
    """Project generation-only metrics from the exact first validation, with no second draw."""
    return dict(status=first["status"], elapsedMs=first["cumulativeMs"], tokens=first["tokens"],
                validationMs=first["validationMs"], attempt=first["attempt"])
