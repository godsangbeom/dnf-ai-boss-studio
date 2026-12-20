"""Search only schema-valid edits satisfying every extracted hard requirement."""
from copy import deepcopy
from time import perf_counter
from math import hypot

from constraints import check, EDITABLE
from geometry import SPEED, START, RADIUS
from repair import diff, intent
from validation import validate
from validation_config import Resolution, RULES

MAX_CANDIDATES = 24
SEARCH_SECONDS = 3.0


def stagnates(previous, current, changes):
    if not changes or previous["status"]!="FAIL" or current["status"]!="FAIL":
        return False
    def signature(report):
        last = (report["samples"] or [{}])[-1]
        return (sorted((i["code"],tuple(i["attackIds"])) for i in report["issues"]),
                report["pathExists"], last.get("safeRatio"), last.get("reachableRatio"))
    return (signature(previous)==signature(current)
            and abs((previous["failureTimeMs"] or 0)-(current["failureTimeMs"] or 0))<=5
            and all(isinstance(d["before"],int) and isinstance(d["after"],int)
                    and abs(d["after"]-d["before"]) <= (5 if d["field"].endswith("Ms") else 1)
                    for d in changes))


def edits(pattern, report, spec, difficulty):
    attacks = pattern["attacks"]
    fields = spec["required"].get("attacks", [])
    ids = [i for i in report["attackIds"] if 1 <= i <= len(attacks)]
    if not ids:
        ids = list(range(1, len(attacks)+1))
    blocked = {i for e in report["issues"] if e["code"]=="FULL_GRID" for i in e["attackIds"]}
    last = (report["samples"] or [{}])[-1]
    lost = report["failureTimeMs"]
    distance = round((lost or 0)*SPEED)
    rules = RULES[difficulty]
    # Try moving a blocking line away from the safe pocket before changing timing.
    ids.sort(key=lambda i:(i not in blocked, attacks[i-1]["type"]!="line"))
    for i in ids:
        a = attacks[i-1]
        if a["type"]=="line" and (blocked or lost):
            for size in (a["width"]//2+2*RADIUS, a["width"]+2*RADIUS, 240):
                for axis in ("x","y"):
                    for sign in (-1,1):
                        yield i, {axis:a[axis]+sign*size}
    for i in ids:
        a = attacks[i-1]
        fixed = fields[i-1] if i <= len(fields) else {}
        if lost and last.get("reachableRatio")==0 and a["type"]=="circle":
            offset = hypot(a["x"]-START[0],a["y"]-START[1])
            yield i, {"radius":max(1,int(distance+offset-RADIUS-36))}
        if "fireMs" not in fixed:
            for delay in (110, 440, 880):
                yield i, {"warningMs":max(rules.min_warning,a["warningMs"]+delay)}
                yield i, {"startMs":a["startMs"]+delay}
        elif "startMs" not in fixed and a["warningMs"] < rules.min_warning:
            yield i, {"startMs":fixed["fireMs"]-rules.min_warning,"warningMs":rules.min_warning}
        for factor in (.8,.5):
            yield i, {"durationMs":max(5, min(rules.max_active_ms, round(a["durationMs"]*factor)))}
            for k in ("radius","width","innerRadius"):
                if k in a:
                    yield i, {k:round(a[k]*(2-factor if k=="innerRadius" else factor))}
        for axis in ("x","y"):
            if axis in a:
                for shift in (-120,120):
                    yield i, {axis:a[axis]+shift}


def search(pattern, report, spec, difficulty, original=None, limit=MAX_CANDIDATES, seconds=SEARCH_SECONDS):
    start = perf_counter()
    tested, seen = [], set()
    timed_out = False
    evaluations = 0
    fields = spec["required"].get("attacks",[])
    for i, edit in edits(pattern, report, spec, difficulty):
        if evaluations>=limit:
            break
        remaining = seconds - (perf_counter()-start)
        if remaining<=0:
            timed_out = True
            break
        a = pattern["attacks"][i-1]
        fixed = fields[i-1] if i<=len(fields) else {}
        key = (i, tuple(sorted(edit.items())))
        if (key in seen or any(k not in EDITABLE or k in fixed for k in edit)
                or all(a[k]==v for k,v in edit.items())):
            continue
        seen.add(key)
        candidate = deepcopy(pattern)
        candidate["attacks"][i-1].update(edit)
        if check(spec,candidate)["status"]!="PASS" or not intent(original or pattern,candidate)["preserved"]:
            continue
        evaluations += 1
        result = validate(candidate,difficulty,Resolution(max_seconds=min(Resolution.max_seconds,remaining)))
        if result["static"]["status"]=="FAIL" and any(e["code"] in ("SCHEMA","RELATION") for e in result["issues"]):
            continue
        changes = diff(original or pattern,candidate)
        cost = sum(abs(d["after"]-d["before"])/max(1,abs(d["before"]),abs(d["after"]))
                   if isinstance(d["before"],int) and isinstance(d["after"],int) else 1 for d in changes)
        tested.append(dict(pattern=candidate, changes=diff(pattern,candidate), cost=round(cost,6),
                           status=result["status"], requirements="PASS", failureTimeMs=result["failureTimeMs"],
                           issues=[e["code"] for e in result["issues"]],
                           last=(result["samples"] or [None])[-1]))
        if any(e["code"]=="BUDGET" for e in result["issues"]):
            timed_out = True
            break
    tested.sort(key=lambda x:(x["status"]!="PASS",len(x["issues"]),x["cost"]))
    passed = sum(r["status"]=="PASS" for r in tested)
    return dict(state="FOUND" if passed else "NO_FEASIBLE_CANDIDATE", tested=evaluations,
                passed=passed, timeLimited=timed_out, elapsedMs=round((perf_counter()-start)*1000,2),
                best=tested[:3])
