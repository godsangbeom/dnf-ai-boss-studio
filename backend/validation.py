from dataclasses import asdict, dataclass
from time import perf_counter
from typing import Callable

from pydantic import ValidationError

from geometry import CONTACT, SPEED, distance_to_area
from pathfinding import BudgetExceeded, grid, solve
from pattern import Pattern, attacks
from validation_config import RULES, Resolution


@dataclass
class Hazard:
    id: int
    fire: int
    end: int
    damage: int
    distance: Callable | None
    cells: set[int]


def validate(raw, difficulty="normal", config=Resolution()):
    started = perf_counter()
    deadline = started + config.max_seconds
    issues, samples, overlaps = [], [], []
    result = dict(status="UNKNOWN", difficulty=difficulty, static=dict(status="UNKNOWN", overlaps=overlaps),
                  pathExists=None, failureTimeMs=None, attackIds=[], issues=issues, samples=samples,
                  path=[], gridPx=config.grid_px, stepMs=config.step_ms, collisionStepMs=1)

    def issue(code, ids, time, message, suggestion, field=None, severity="FAIL"):
        issues.append(dict(code=code, attackIds=ids, timeMs=time, message=message,
                           suggestion=suggestion, field=field, severity=severity))

    def finish():
        result["elapsedMs"] = round((perf_counter()-started)*1000, 3)
        result["attackIds"] = sorted({i for e in issues for i in e["attackIds"]})
        if any(e["severity"] == "FAIL" for e in issues):
            result["status"] = "FAIL"
        elif result["pathExists"]:
            result["status"] = "PASS"
        return result

    items = raw.get("attacks") if isinstance(raw, dict) else None
    if isinstance(items, list) and len(items) > attacks["maxItems"]:
        issue("SCHEMA", [], None, "공격 개수 초과", "공격을 64개 이하로 줄이세요.", "attacks")
        result["static"]["status"] = "FAIL"
        return finish()
    try:
        pattern = Pattern.model_validate(raw)
    except ValidationError as exc:
        # The shared Pydantic union includes errors from nonmatching variants.
        for err in exc.errors(include_input=False, include_url=False, include_context=False):
            loc = err["loc"]
            ids = []
            if len(loc) >= 2 and loc[0] == "attacks" and isinstance(loc[1], int):
                i = loc[1]
                ids = [i+1]
                item = items[i]
                kind = item.get("type") if isinstance(item, dict) else None
                if kind not in ("circle", "line", "sector", "donut", "tracking"):
                    if any(e["attackIds"] == ids for e in issues):
                        continue
                    issue("TYPE", ids, None, "지원하지 않는 공격 유형", "지원하는 5종 중 하나를 선택하세요.", "type")
                    continue
                if len(loc) > 2 and loc[2] != kind.title():
                    continue
                loc = loc[:2] + loc[3:]
            if not loc and isinstance(items, list):
                for i, item in enumerate(items):
                    if not isinstance(item, dict):
                        continue
                    for key, limit in (("innerRadius", "radius"), ("lockMs", "warningMs")):
                        if key in item and item[key] >= item[limit]:
                            issue("RELATION", [i+1], item["startMs"], "속성 간 범위 오류",
                                  f"{key} 값을 {limit} 미만으로 줄이세요.", key)
                if issues:
                    break
            issue("SCHEMA", ids, None, "필수 속성, 타입 또는 범위 오류",
                  "공유 v1 스키마의 필수 필드와 허용 범위를 확인하세요.",
                  ".".join(map(str, loc))[:120] or "pattern")
            if len(issues) >= 64:
                break
        result["static"]["status"] = "FAIL"
        return finish()

    rules = RULES[difficulty]
    result["static"]["rules"] = asdict(rules)
    hazards = []
    tracking = []
    for i, a in enumerate(pattern.attacks, 1):
        fire = a.startMs+a.warningMs
        if a.warningMs < rules.min_warning:
            issue("WARNING", [i], a.startMs, "예고 시간 부족", f"{rules.min_warning}ms 이상 확보하세요.", "warningMs")
        if a.damage > rules.max_damage:
            issue("DAMAGE", [i], fire, "단일 피해 과다", f"피해를 {rules.max_damage} 이하로 줄이세요.", "damage")
        if a.durationMs > rules.max_active_ms:
            issue("DURATION", [i], fire, "공격 지속 시간 초과", f"{rules.max_active_ms}ms 이하로 줄이세요.", "durationMs")
        if a.type == "tracking":
            tracking.append(i)
        hazards.append(Hazard(i, fire, fire+a.durationMs, a.damage,
                              None if a.type == "tracking" else distance_to_area(a), set()))

    total = max(a.end for a in hazards)
    events = sorted({t for a in hazards for t in (a.fire, a.end)})
    intervals = []
    for t, end in zip(events, events[1:]):
        active = [a for a in hazards if a.fire <= t < a.end]
        fixed = [a for a in active if a.distance]
        if fixed:
            intervals.append((t, fixed))
        if len(active) < 2:
            continue
        ids = [a.id for a in active]
        burst = sum(a.damage for a in active)
        overlaps.append(dict(startMs=t, endMs=end, attackIds=ids, potentialDamage=burst))
        if len(active) > rules.max_simultaneous and burst > rules.max_burst:
            issue("BURST", ids, t, "동시 공격 수와 잠재 피해 모두 초과",
                  f"동시 공격을 {rules.max_simultaneous}개 이하로 분산하거나 합산 피해를 {rules.max_burst} 이하로 줄이세요.")

    try:
        points = grid(config, total)
        result["cellCount"] = len(points)
        for a in hazards:
            if perf_counter() > deadline:
                raise BudgetExceeded
            if a.distance:
                a.cells = {i for i, p in enumerate(points) if a.distance(*p) <= CONTACT}
        for t, group in intervals:
            if perf_counter() > deadline:
                raise BudgetExceeded
            if len(set().union(*(a.cells for a in group))) == len(points):
                issue("FULL_GRID", [a.id for a in group], t, "모든 격자점이 동시에 피격됨",
                      "공격 반경을 줄이거나 발동 시각을 분산하세요.")
        result["static"]["status"] = "FAIL" if issues else ("UNKNOWN" if tracking else "PASS")
        if tracking:
            for i in tracking:
                lock = hazards[i-1].fire - pattern.attacks[i-1].lockMs
                issue("TRACKING", [i], lock, "위치 고정 시점의 추적 중심이 경로에 따라 달라집니다.",
                      "고정 중심 공격으로 바꾸어 재검증하세요.", severity="UNKNOWN")
        elif config.grid_px * 2**0.5 > SPEED * config.step_ms:
            issue("RESOLUTION", [], None, "한 단계에서 대각선 이동 불가",
                  "시간 간격을 늘리거나 격자를 줄이세요.", severity="UNKNOWN")
        else:
            route, failure, ids = solve(points, hazards, total, config, deadline, samples)
            if failure is not None:
                result.update(pathExists=False, failureTimeMs=failure)
                issue("NO_PATH", ids, failure, "도달 가능한 무피격 경로 소진",
                      "발동을 늦추거나 인접한 안전 지대를 넓히세요.")
            elif route is None:
                issue("REPLAY", [], None, "정수 ms 재생 시 경로 불일치",
                      "안전 여유를 늘리거나 해상도를 바꾸세요.", severity="UNKNOWN")
            else:
                result.update(pathExists=True, path=route)
    except BudgetExceeded:
        issue("BUDGET", [], None, "계산량 또는 시간 한도 초과", "길이를 줄이거나 격자를 넓히세요.", severity="UNKNOWN")
    if result["static"]["status"] == "UNKNOWN" and any(e["severity"] == "FAIL" for e in issues):
        result["static"]["status"] = "FAIL"
    return finish()
