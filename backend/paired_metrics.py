"""Paired offline endpoints for V2. Reads only already-generated artifacts."""



def percent(num, den):
    return round(100*num/den, 3) if den else None


def measure(record, case, arm, compliant):
    result = record[arm]
    steps = result["attempts"]
    first = steps[0]
    initial = result["initial"]
    # Unmodified arms expose the same initial candidate even on an abstention.
    final = initial if len(steps)==1 else result["final"]
    end = next((s for s in reversed(steps) if final and s["after"]==final), None)
    conflict = bool(record["D"].get("conflict"))
    error = result["status"] in (None, "ERROR")
    def passes(step):
        return bool(step and step["validation"] and step["validation"]["status"]=="PASS")
    initial_meets = compliant(case,initial)
    initial_ok = first["status"]=="PASS" and initial_meets and passes(first) and not conflict
    meets = not error and compliant(case,final)
    complete = result["status"]=="PASS" and not conflict and passes(end) and meets
    repairable = record["D"]["repairCount"]>0
    searches = [s["search"] for s in steps if "search" in s]
    offered = adopted = 0
    for prev, cur in zip(steps, steps[1:]):
        options = [b["pattern"]["attacks"] for b in prev.get("search",{}).get("best",[]) if b["status"]=="PASS"]
        if options and cur["after"] and isinstance(cur["after"],dict):
            offered += 1
            adopted += cur["after"].get("attacks") in options
    return dict(initialPlay=passes(first), initialMeets=initial_meets, initialJoint=initial_ok,
                finalPlay=passes(end) and not error, finalMeets=meets, joint=complete,
                conflict=conflict, repairable=repairable, repaired=len(steps)>1,
                unconfirmed=bool(passes(end) and meets and not complete),
                returned=bool(final), searches=len(searches),
                noCandidate=sum(s["passed"]==0 for s in searches),
                searchMs=round(sum(s["elapsedMs"] for s in searches),3),
                tested=sum(s["tested"] for s in searches), passedCandidates=sum(s["passed"] for s in searches),
                offered=offered, adopted=adopted,
                initialFail=first["status"]=="FAIL", extractionUnknown=first["rejection"]=="UNCERTAIN")


def aggregate(rows):
    n = len(rows)
    stats = {}
    for k in ("initialPlay","initialMeets","initialJoint","finalPlay","finalMeets","joint","conflict",
              "repairable","repaired","returned","initialFail","extractionUnknown","unconfirmed"):
        stats[k] = sum(r[k] for r in rows)
        stats[k+"Pct"] = percent(stats[k], n)
    for k in ("searches","noCandidate","tested","passedCandidates","offered","adopted","searchMs"):
        stats[k] = round(sum(r[k] for r in rows),3)
    for s in ("UNKNOWN","ERROR"):
        stats[s+"Pct"] = percent(sum(r["status"]==s for r in rows),n)
    stats["adoptionPct"] = percent(stats["adopted"],stats["offered"])
    stats["candidatePct"] = percent(stats["passedCandidates"],stats["tested"])
    stats["jointGainPp"] = percent(stats["joint"]-stats["initialJoint"],n)
    stats["failRecovered"] = sum(r["initialFail"] and r["joint"] for r in rows)
    stats["failRecoveryPct"] = percent(stats["failRecovered"],stats["initialFail"])
    stats["repairSuccess"] = sum(r["repaired"] and r["joint"] for r in rows)
    stats["repairSuccessPct"] = percent(stats["repairSuccess"],stats["repaired"])
    stats["jointAt"] = {str(i):sum(r["repairs"]==i and r["joint"] for r in rows) for i in range(4)}
    return stats
