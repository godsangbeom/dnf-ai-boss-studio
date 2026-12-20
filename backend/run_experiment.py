"""Paired comparison CLI. One immutable initial generation per case."""
import argparse
import asyncio
import hashlib
import json
import os
import re
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from agent import AgentRequest, events, MAX_REPAIRS, TOTAL_SECONDS
from generation import settings
from validation_config import RULES, Resolution

BACKEND = Path(__file__).resolve().parent
ROOT = BACKEND.parent / "experiments"
RESULTS = ROOT / "results"
PILOT = ["E01", "N06", "H07"]


def now():
    return datetime.now(timezone.utc).isoformat()


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8")
    tmp.replace(path)


def digest(files):
    h = hashlib.sha256()
    for path in files:
        h.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def dataset(edge=False):
    path = ROOT / ("edge_cases.json" if edge else "prompts.json")
    if digest([path]) != read(ROOT / "frozen.json")[path.name]:
        raise SystemExit("Dataset changed. Register a new protocol before running.")
    return read(path)


def protocol(cases, mode, model, edge, strategy="v1"):
    files = [BACKEND / name for name in ("generation.py", "agent.py", "repair.py", "validation.py",
             "pattern.py", "validation_config.py", "pathfinding.py", "geometry.py", "requirements.lock")]
    files.append(BACKEND.parent / "shared/pattern.schema.json")
    files.extend([BACKEND/"constraints.py", BACKEND/"candidates.py"])
    return dict(ids=[p["id"] for p in cases], source=mode, model=model, edge=edge, strategy=strategy,
                dataset=read(ROOT/"frozen.json"), implementation=digest(files),
                rules={k: asdict(v) for k, v in RULES.items()}, resolution=asdict(Resolution()),
                maxRepairs=MAX_REPAIRS, timeoutSeconds=TOTAL_SECONDS, structuredOutputs=True)


def result_from_first(result):
    first = {k:v for k,v in result["attempts"][0].items() if k not in ("search","cumulativeMsWithSearch")}
    return dict(attempts=[first], initial=result["initial"], final=result["initial"],
                status=first["status"], reason=first["rejection"] or first["status"],
                elapsedMs=first["cumulativeMs"], repairCount=0,
                llmCalls=int(result["source"] == "openai"), source=result["source"])


def interrupted(path, meta, pending):
    """Never repeat a possibly paid call. Preserve its slot and flag the missing outcome."""
    name, arm = pending["id"], pending["arm"]
    file = path/(name+".json")
    entry = read(file) if file.exists() else dict(id=name)
    if arm in entry or len(entry.get("checkpoint", [])) > pending["attempt"]:
        return
    history = entry.pop("checkpoint", [])
    if arm == "B" and not history:
        history = entry["A"]["attempts"].copy()
    source = meta["protocol"]["source"]
    initial = history[0]["after"] if history and not history[0]["rejection"] else None
    last = next((r["after"] for r in reversed(history) if not r["rejection"]), None)
    history.append(dict(attempt=pending["attempt"], source=source, before=last, after=None,
                        rejection="INTERRUPTED", status="ERROR", validation=None, tokens=None,
                        cumulativeMs=None, changes=[], llmMs=None, validationMs=None))
    entry[arm] = dict(attempts=history, state="ERROR", status="ERROR", reason="INTERRUPTED",
                      initial=initial, final=last, elapsedMs=None, repairCount=len(history)-1,
                      llmCalls=len(history) if source=="openai" else 0, source=source)
    if arm in ("C","D"):
        entry["A"] = result_from_first(entry[arm])
    save(file, entry)
    print(name, arm, "INTERRUPTED: possibly billed slot retained, no replay", flush=True)


async def branch(path, meta, case, arm, record):
    history = record.get("checkpoint", [])
    if not history and arm == "B":
        history = record["A"]["attempts"]
    request = AgentRequest(prompt=case["prompt"], difficulty=case["difficulty"],
                           strategy=meta["protocol"]["strategy"])
    stream = events(request, history=history, blind=arm=="B", experiment=True)
    async for event in stream:
        state = event["state"]
        if state in ("GENERATING", "REPAIRING"):
            if meta["reserved"] >= meta["budget"]:
                await stream.aclose()
                return "BUDGET"
            meta["reserved"] += 1
            meta["pending"] = dict(id=case["id"], arm=arm, attempt=event["attempt"], at=now())
            save(path/"manifest.json", meta)
            print(f"  {arm} {state} {event['attempt']} | {meta['reserved']}/{meta['budget']}", flush=True)
        elif state == "VALIDATED":
            history = [*history, event["row"]]
            record["checkpoint"] = history
            save(path/(case["id"]+".json"), record)
            meta["pending"] = None
            save(path/"manifest.json", meta)
        elif "attempts" in event:
            record[arm] = event
            if arm in ("C","D"):
                record["A"] = result_from_first(event)
            record.pop("checkpoint", None)
            record["updated"] = now()
            save(path/(case["id"]+".json"), record)
            meta["pending"] = None
            save(path/"manifest.json", meta)
            print(f"  {arm} {event['state']} {event['reason']} {event['elapsedMs']}ms", flush=True)
            return event["state"]


async def run(path, cases, spec, with_b=False, cap=None):
    manifest = path/"manifest.json"
    maximum = len(cases)*(1+MAX_REPAIRS*(2 if with_b else 1))
    budget = maximum if cap is None else min(cap, maximum)
    if manifest.exists():
        meta = read(manifest)
        if meta["protocol"] != spec or (meta["withB"] and not with_b):
            raise SystemExit("Resume requires the original dataset, model, method and settings.")
        if meta["pending"]:
            interrupted(path, meta, meta["pending"])
            meta["pending"] = None
        if cap is None and meta["withB"] == with_b:
            budget = meta["budget"]
    else:
        meta = dict(protocol=spec, started=now(), reserved=0, pending=None)
    meta.update(budget=budget, withB=with_b, updated=now())
    save(manifest, meta)
    primary = spec.get("primary","C")
    for arm in ([primary, "B"] if with_b else [primary]):
        for i, case in enumerate(cases, 1):
            name = case["id"]
            file = path/(name+".json")
            record = read(file) if file.exists() else dict(id=name, difficulty=case["difficulty"], group=case["group"])
            if arm in record:
                continue
            print(f"[{spec['source']}] {i}/{len(cases)} {name} {arm}", flush=True)
            if arm == "B" and record["A"]["status"] == "ERROR":
                record["B"] = record["A"]
                save(file, record)
                continue
            outcome = await branch(path, meta, case, arm, record)
            if outcome in ("BUDGET", "ERROR"):
                print("Stopped:", outcome, flush=True)
                return outcome
    return "COMPLETE"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", required=True, choices=["mock", "openai"])
    parser.add_argument("--run", required=True)
    parser.add_argument("--strategy", choices=["v1", "v2"], default="v1")
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--pilot", action="store_true")
    selection.add_argument("--full", action="store_true")
    selection.add_argument("--limit", type=int, choices=range(1, 31))
    selection.add_argument("--edge", action="store_true")
    parser.add_argument("--with-b", action="store_true")
    parser.add_argument("--max-calls", type=int)
    args = parser.parse_args()
    if args.run.lower() in ("pilot-v1","pilot-v2"):
        parser.error("Pilot is archived; use a new run name")
    if not re.fullmatch("[a-zA-Z0-9_-]{1,60}", args.run) or (args.max_calls is not None and args.max_calls < 1):
        parser.error("Invalid run name or call limit")
    load_dotenv(BACKEND/".env")
    if args.mode == "openai" and os.getenv("GENERATION_MODE") != "openai":
        parser.error("Configure GENERATION_MODE=openai in the backend first")
    os.environ["GENERATION_MODE"] = args.mode
    source, _, model = settings()
    cases = dataset(args.edge)
    if args.pilot:
        cases = [p for p in cases if p["id"] in PILOT]
    cases = cases[:args.limit]
    path = RESULTS/args.run
    path.mkdir(parents=True, exist_ok=True)
    spec = protocol(cases, source, model, args.edge, args.strategy)
    if args.strategy=="v2":
        spec["primary"] = "D"
    if args.run=="full-v2" and (not args.full or args.strategy!="v2" or source!="openai" or model!="gpt-4.1-mini"):
        parser.error("full-v2 requires the registered full dataset, V2 and gpt-4.1-mini")
    from analyze_experiment import analyze
    with (path/"run.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = asyncio.run(run(path, cases, spec, args.with_b, args.max_calls))
        analyze(path)
    if result != "COMPLETE":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
