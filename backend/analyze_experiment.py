"""Offline analysis. Never opens .env or makes a model call."""
import argparse
import csv
import math
from collections import Counter
from statistics import mean, median

from repair import metrics
from run_experiment import RESULTS, read, save, dataset
from experiment_charts import render
from paired_metrics import aggregate, measure

STATES = ["PASS", "FAIL", "UNKNOWN", "ERROR"]


def area(attack):
    if attack["type"] == "line":
        return attack["length"]*attack["width"]
    return math.pi*(attack["radius"]**2-attack.get("innerRadius", 0)**2)*attack.get("angle", 360)/360


def compliant(case, pattern):
    if not pattern:
        return False
    attacks = pattern["attacks"]
    if len(attacks) != case["count"] or [a["type"] for a in attacks] != case["types"]:
        return False
    starts = [a["startMs"]+a["warningMs"] for a in attacks]
    ends = [s+a["durationMs"] for s, a in zip(starts, attacks)]
    rules = case["requirements"]
    for i, fields in enumerate(rules["fields"]):
        values = dict(attacks[i], fireMs=starts[i])
        if any(values.get(k) != v for k, v in fields.items()):
            return False
    if rules["timing"] == "overlap":
        return max(starts) < min(ends)
    return all(0 <= start-end <= (200 if rules["timing"]=="tight" else math.inf)
               for start, end in zip(starts[1:], ends))


def pct(x, y):
    return round(100*x/y, 3) if y else None


def row(case, arm, result):
    attempts = result["attempts"]
    first, final = result["initial"], result["final"]
    status = result["status"] or "ERROR"
    codes = set()
    for a in attempts:
        if a["rejection"]:
            codes.add(a["rejection"])
        if a["validation"]:
            codes.update(i["code"] for i in a["validation"]["issues"])
    r = dict(id=case["id"], difficulty=case["difficulty"], group=case["group"], method=arm,
             source=result["source"], initial=attempts[0]["status"], status=status,
             reason=result["reason"], issues="|".join(sorted(codes)), elapsedMs=result["elapsedMs"],
             repairs=result["repairCount"], calls=result["llmCalls"],
             meets=bool(status != "ERROR" and compliant(case, final)),
             countKept=None, typesKept=None, damagePct=None, areaPct=None, durationPct=None)
    for key in ("input_tokens", "output_tokens"):
        vals = [(a["tokens"] or {}).get(key) for a in attempts]
        r[key] = sum(vals) if all(v is not None for v in vals) else None
    if first and final and status != "ERROR":
        before, after = metrics(first), metrics(final)
        r.update(countKept=before["count"] == after["count"], typesKept=before["types"] == after["types"],
                 damagePct=pct(after["damage"]-before["damage"], before["damage"]),
                 durationPct=pct(after["durationMs"]-before["durationMs"], before["durationMs"]))
        x, y = [sum(map(area, p["attacks"])) for p in (first, final)]
        r["areaPct"] = pct(y-x, x)
    return r


def summarize(rows):
    n = len(rows)
    initial = Counter(r["initial"] for r in rows)
    counts = Counter(r["status"] for r in rows)
    paired = [r for r in rows if r["countKept"] is not None]
    times = sorted(r["elapsedMs"] for r in rows if r["elapsedMs"] is not None)
    recovered = sum(r["initial"]=="FAIL" and r["status"]=="PASS" for r in rows)
    failures = Counter(c for r in rows for c in r["issues"].split("|") if c)
    out = dict(n=n, initialDistribution={s:initial[s] for s in STATES}, distribution={s:counts[s] for s in STATES},
               initialPct=pct(initial["PASS"], n), passPct=pct(counts["PASS"], n),
               gainPp=pct(counts["PASS"]-initial["PASS"], n),
               recovered=recovered, recoveryPct=pct(recovered, initial["FAIL"]),
               timingN=len(times), meanMs=round(mean(times), 2) if times else None,
               medianMs=round(median(times), 3) if times else None,
               p95Ms=times[math.ceil(.95*len(times))-1] if times else None,
               avgRepairs=round(mean(r["repairs"] for r in rows), 3) if n else None,
               calls=sum(r["calls"] for r in rows), intentN=len(paired),
               countKeptPct=pct(sum(r["countKept"] for r in paired), len(paired)),
               typesKeptPct=pct(sum(r["typesKept"] for r in paired), len(paired)),
               meetsPct=pct(sum(r["meets"] for r in rows), n),
               meetsAndPassPct=pct(sum(r["meets"] and r["status"]=="PASS" for r in rows), n),
               issues=dict(failures), successfulAt={str(i):sum(r["repairs"]==i and r["status"]=="PASS"
                                                              for r in rows) for i in range(4)})
    for key in ("areaPct", "damagePct", "durationPct"):
        out[key] = round(mean(r[key] for r in paired), 3) if paired else None
    for key in ("input_tokens", "output_tokens"):
        available = [r[key] for r in rows if r[key] is not None]
        out[key] = sum(available) if available else None
        out[key+"_n"] = len(available)
    if rows and "joint" in rows[0]:
        out.update(aggregate(rows))
    return out


def write_report(path, summary, rows):
    tag = "Mock 규칙 시연 · 모델 성능 평가 제외" if summary["source"]=="mock" else "OpenAI " + summary["model"]
    lines = [f"# {path.name} · {tag} · {summary['strategy']}", "", summary["started"],
             f"계획 {summary['planned']}건 · " + ("완료" if summary["complete"] else "부분 실행"),
             f"API 호출 슬롯 {summary['actualCalls']}회 · 중단으로 확인 불가 {summary['uncertainCalls']}회",
             "", "평가식과 제한 사항은 [실험 계획](../../REPORT.md)을 참고한다."]
    if "D" in summary["methods"]:
        lines += ["", "## 주 평가 지표 · 회피 및 명시 요구 동시 충족", "",
                  "회피와 요구는 개별 진단이다. 수정이 없는 경우 최초 생성물을 동일하게 채점한다. 동시 성공에는 독립 채점 두 조건과 에이전트 PASS가 모두 필요하다. 충돌·UNKNOWN·ERROR는 성공에서 제외한다.",
                  "repairable은 최초 판정 뒤 실제로 D 수정에 진입한 동일 ID다. 물리적으로 풀리는 모든 표본을 의미하지 않는다.",
                  "", "|표본|방법|n|회피 최초→최종|요구 최초→최종|동시 최초→최종|동시 %|차이 %p|최초 FAIL 회복|수정 성공|충돌|",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for group, methods in summary["sections"].items():
            for arm, s in methods.items():
                if s["n"]:
                    lines.append(f"|{group}|{arm}|{s['n']}|{s['initialPlay']}→{s['finalPlay']}|"
                                 f"{s['initialMeets']}→{s['finalMeets']}|{s['initialJoint']}→{s['joint']}|"
                                 f"{s['jointPct']}|{s['jointGainPp']}|{s['failRecovered']}/{s['initialFail']}|"
                                 f"{s['repairSuccess']}/{s['repaired']}|{s['conflict']}|")
        lines += ["", "## 후보 및 보존 · 전체 실행", "",
                  "|방법|탐색 ms|후보 통과/검사|채택/제시 후 응답|보존 비교 n|개수 유지 %|유형 유지 %|면적 Δ%|피해 Δ%|길이 Δ%|",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for arm,s in summary["sections"]["all"].items():
            if s["n"]:
                lines.append(f"|{arm}|{s['searchMs']}|{s['passedCandidates']}/{s['tested']}|"
                             f"{s['adopted']}/{s['offered']}|{s['intentN']}|{s['countKeptPct']}|"
                             f"{s['typesKeptPct']}|{s['areaPct']}|{s['damagePct']}|{s['durationPct']}|")
        lines += ["", "분모 0은 해당 없음이다. 보존 지표는 최초 및 최종 채택 JSON이 있는 쌍만 사용한다. 입력 및 출력 토큰 합산 시 A의 비용을 D에 더하지 않는다."]
        note = path/"FINDINGS.md"
        if note.exists():
            lines += ["",note.read_text(encoding="utf8")]
        lines += ["", "## 상태와 실행 비용", "", "아래 PASS는 독립 채점 전 에이전트 상태이며 최초·최종 %는 이 상태의 비율이다."]
    for section, methods in summary["sections"].items():
        if not any(r["n"] for r in methods.values()):
            continue
        lines += ["", "## "+section, "",
                  "|방법|n|PASS/FAIL/UNKNOWN/ERROR|최초 %|최종 %|차이 %p|회복 %|요구 충족 %|평균 ms|중앙 ms|P95 ms|수정 평균|호출|입력 토큰|출력 토큰|",
                  "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for arm, r in methods.items():
            values = [arm, r["n"], "/".join(str(r["distribution"][s]) for s in STATES)]
            values += [r[k] for k in ("initialPct","passPct","gainPp","recoveryPct","meetsPct","meanMs",
                                       "medianMs","p95Ms","avgRepairs","calls","input_tokens","output_tokens")]
            lines.append("|"+"|".join("—" if v is None else str(v) for v in values)+"|")
    lines += ["", "## 실패·미판정 및 명시 요구 미충족", ""]
    for r in rows:
        if r["status"]!="PASS" or not r["meets"]:
            lines.append(f"- {r['id']} {r['method']} · {r['status']} · {r['issues'] or '—'} · 요구 충족 {r['meets']}")
    (path/"REPORT.md").write_text("\n".join(lines)+"\n", encoding="utf8")


def analyze(path):
    meta = read(path/"manifest.json")
    spec = meta["protocol"]
    cases = {c["id"]:c for c in dataset(spec["edge"])}
    primary = spec.get("primary","C")
    arms = ["A", primary] + (["B"] if meta["withB"] else [])
    rows, physical = [], []
    for name in spec["ids"]:
        file = path/(name+".json")
        if not file.exists():
            continue
        record = read(file)
        for arm in arms:
            if arm not in record:
                continue
            result = record[arm]
            entry = row(cases[name], arm, result)
            if primary=="D":
                entry.update(measure(record,cases[name],arm,compliant))
                entry["meets"] = entry["finalMeets"]
            rows.append(entry)
            if arm != "A":
                physical.extend(result["attempts"][int(arm=="B"):])
        if "checkpoint" in record:
            physical.extend(record["checkpoint"][int(primary in record):])
    valid = Counter(r["id"] for r in rows if r["status"] in ("PASS", "FAIL") and r["initial"] in ("PASS", "FAIL"))
    groups = ["all", "evaluable", "easy", "normal", "hard", "general", "challenge", "tracking"]
    if primary=="D":
        groups += ["repairable","eligible"]
    sections = {}
    for group in groups:
        subset = [r for r in rows if group in ("all", r["difficulty"], r["group"])
                  or (group=="repairable" and r["repairable"])
                  or (group=="eligible" and not r["conflict"] and valid[r["id"]]==len(arms))
                  or (group=="evaluable" and valid[r["id"]]==len(arms))]
        sections[group] = {a:summarize([r for r in subset if r["method"]==a]) for a in arms}
        if primary=="D":
            for s in sections[group].values():
                if not s["n"]:
                    s.update(aggregate([]))
    usage = {}
    for k in ("input_tokens", "output_tokens"):
        vals = [(a["tokens"] or {}).get(k) for a in physical]
        known = [v for v in vals if v is not None]
        usage[k] = sum(known) if known else None
        usage[k+"_known"] = len(known)
    summary = dict(run=path.name, source=spec["source"], model=spec["model"], started=meta["started"],
                   strategy=spec.get("strategy","v1"),
                   planned=len(spec["ids"]), methods=arms, sections=sections,
                   actualCalls=meta["reserved"] if spec["source"]=="openai" else 0,
                   uncertainCalls=sum(a["rejection"]=="INTERRUPTED" for a in physical),
                   usage=usage, complete=len(rows)==len(spec["ids"])*len(arms))
    save(path/"summary.json", summary)
    write_report(path, summary, rows)
    with (path/"results.csv").open("w", newline="", encoding="utf-8-sig") as f:
        if rows:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    if rows:
        render(path, summary)
    print(path.name, spec["source"], {k:(v["n"], v["passPct"]) for k, v in sections["all"].items()})
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    args = parser.parse_args()
    if args.run.lower() in ("pilot-v1","pilot-v2"):
        parser.error("Archived pilots are read-only")
    if not args.run.replace("-", "").replace("_", "").isalnum():
        parser.error("Invalid run name")
    analyze(RESULTS/args.run)
