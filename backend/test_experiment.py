import json
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from fastapi import HTTPException

from analyze_experiment import analyze, compliant, row, summarize
from experiment_charts import CHARTS
from run_experiment import dataset, protocol, run, read, save, PILOT


class ExperimentTests(unittest.IsolatedAsyncioTestCase):
    def test_paired_outcome_excludes_conflict_and_unknown(self):
        from paired_metrics import measure, aggregate
        sample = {"attacks":[]}
        observed = []
        for state in ("PASS","UNKNOWN","FAIL","ERROR"):
            trial = dict(initial=sample,final=sample,status=state,repairCount=0,
                         attempts=[dict(after=sample,validation=dict(status="PASS"),status=state,rejection=None)])
            record = dict(A=trial,D=dict(trial,conflict=state=="FAIL"))
            metrics = measure(record,self.cases[0],"A",lambda c,p:True)
            observed.append(dict(metrics,status=state,repairs=0))
        result = aggregate(observed)
        self.assertEqual(result["jointPct"],25)
        self.assertEqual(result["conflict"],1)
        self.assertEqual(result["UNKNOWNPct"],25)
        self.assertIsNone(result["adoptionPct"])

    def test_adoption_counts_only_sent_passing_candidates(self):
        from paired_metrics import measure
        winner = dict(attacks=[dict(type="circle")])
        step = dict(status="FAIL",rejection=None,validation=dict(status="FAIL"),
                    search=dict(tested=2,passed=1,elapsedMs=5,best=[dict(pattern=winner,status="PASS")]))
        arm = dict(attempts=[step,dict(after=winner,validation=dict(status="PASS"))],
                   status="PASS",initial=winner,final=winner,repairCount=1)
        result = measure(dict(D=arm),self.cases[0],"D",lambda c,p:True)
        self.assertEqual((result["offered"],result["adopted"],result["tested"]),(1,1,2))
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.cases = dataset()[:1]
        self.spec = protocol(self.cases, "mock", None, False)
        config = patch("agent.settings", return_value=("mock", None, None))
        config.start()
        self.addCleanup(config.stop)

    def test_protocol(self):
        cases = dataset()
        self.assertEqual(len({c["id"] for c in cases}), 30)
        self.assertEqual(len(set(PILOT) & {c["id"] for c in cases}), 3)
        counts = Counter((p["difficulty"],p["group"]) for p in cases)
        self.assertEqual(len(counts), 6)
        self.assertEqual(set(counts.values()), {5})
        for p in cases:
            self.assertEqual(len(p["requirements"]["fields"]), p["count"])
            self.assertEqual(len(p["types"]), p["count"])
            self.assertNotIn("tracking", p["types"])
        self.assertTrue(all("tracking" in c["types"] for c in dataset(True)))

    def test_requirements(self):
        p = self.cases[0]
        a = dict(type="circle", x=200, y=240, startMs=0, warningMs=900, durationMs=500)
        r = dict(attacks=[a, a | dict(x=600, startMs=500)])
        self.assertTrue(compliant(p, r))
        r["attacks"][1]["startMs"] = 499
        self.assertFalse(compliant(p, r))
        r["attacks"][1]["startMs"] = 501
        r["attacks"][1]["x"] = 601
        self.assertFalse(compliant(p, r))

    async def test_resume_and_optional_b(self):
        self.assertEqual(await run(self.path,self.cases,self.spec,cap=1), "BUDGET")
        first = read(self.path/"E01.json")["checkpoint"][0]
        self.assertEqual(await run(self.path,self.cases,self.spec,cap=4), "COMPLETE")
        self.assertEqual(await run(self.path,self.cases,self.spec,True), "COMPLETE")
        record = read(self.path/"E01.json")
        for key in "ABC":
            self.assertEqual(record[key]["attempts"][0], first)
        manifest = read(self.path/"manifest.json")
        self.assertEqual(manifest["budget"], 7)
        await run(self.path,self.cases,self.spec,True)
        self.assertEqual(read(self.path/"manifest.json")["reserved"], manifest["reserved"])
        summary = analyze(self.path)
        self.assertEqual(summary["actualCalls"], 0)
        self.assertIsNone(summary["usage"]["input_tokens"])
        self.assertEqual(summary["sections"]["all"]["C"]["recoveryPct"], 100)
        self.assertTrue(all((self.path/(c+".svg")).exists() for c in CHARTS))
        with self.assertRaises(SystemExit):
            await run(self.path,self.cases,self.spec | dict(model="different"),True)

    async def test_error_stops(self):
        cases = dataset()[:2]
        with patch("agent.settings", return_value=("openai", "unused", "test")), \
                patch("agent.request_output", side_effect=HTTPException(502, "secret")) as model:
            result = await run(self.path, cases, protocol(cases,"openai","test",False))
        self.assertEqual(result, "ERROR")
        self.assertEqual(model.await_count, 1)
        self.assertFalse((self.path/"E02.json").exists())
        summary = analyze(self.path)
        self.assertEqual(summary["sections"]["all"]["C"]["distribution"]["ERROR"], 1)
        self.assertEqual(summary["sections"]["evaluable"]["C"]["n"], 0)
        self.assertNotIn("secret", (self.path/"E01.json").read_text(encoding="utf8"))

    async def test_interruption_is_not_rebilled(self):
        await run(self.path,self.cases,self.spec,cap=1)
        file = self.path/"manifest.json"
        manifest = read(file)
        manifest.update(reserved=2, pending=dict(id="E01",arm="C",attempt=1))
        save(file, manifest)
        await run(self.path,self.cases,self.spec,cap=4)
        summary = analyze(self.path)
        self.assertEqual(read(file)["reserved"],2)
        self.assertEqual(summary["sections"]["all"]["C"]["distribution"]["ERROR"],1)
        self.assertEqual(summary["sections"]["all"]["C"]["timingN"],0)

    async def test_blind_and_usage(self):
        def reply(radius, repair=False):
            a = dict(type="circle", x=400, y=360, radius=radius, startMs=0, warningMs=900, durationMs=500, damage=20)
            p = dict(version=1, name="test", attacks=[a])
            return SimpleNamespace(status="completed", output_text=json.dumps(
                dict(pattern=p, explanation="summary") if repair else p),
                usage=SimpleNamespace(input_tokens=10, output_tokens=4, total_tokens=14))
        model = AsyncMock(side_effect=[reply(240),reply(80,True),reply(90,True)])
        with patch("agent.settings", return_value=("openai","unused","test")), patch("agent.request_output",model):
            await run(self.path,self.cases,protocol(self.cases,"openai","test",False),True)
        self.assertEqual(model.await_count, 3)
        self.assertIn("NO_PATH", model.await_args_list[1].args[2])
        self.assertNotIn("NO_PATH", model.await_args_list[2].args[2])
        self.assertNotIn("issues", model.await_args_list[2].args[2])
        s = analyze(self.path)
        self.assertEqual(s["usage"]["input_tokens"],30)
        self.assertEqual(s["sections"]["all"]["B"]["output_tokens"],8)

    async def test_unknown_and_denominators(self):
        case = dataset(True)[:1]
        await run(self.path,case,protocol(case,"mock",None,True))
        summary = analyze(self.path)
        self.assertEqual(summary["sections"]["all"]["A"]["distribution"]["UNKNOWN"],1)
        self.assertIsNone(summary["sections"]["evaluable"]["C"]["passPct"])
        unknown = row(case[0],"C",read(self.path/"T01.json")["C"])
        mixed = summarize([unknown, unknown | dict(initial="FAIL", status="PASS"), unknown | dict(status="ERROR")])
        self.assertEqual(mixed["passPct"],33.333)
        self.assertEqual(mixed["recoveryPct"],100)
