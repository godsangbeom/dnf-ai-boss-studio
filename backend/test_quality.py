"""Offline checks only. No credential or network access required."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, IsolatedAsyncioTestCase, skipUnless
from unittest.mock import AsyncMock, patch

import httpx

from agent import AgentRequest, events
from candidates import search, stagnates
from constraints import extract, check, conflict
from main import app
from repair import diff
from run_experiment import read, RESULTS, dataset, PILOT, protocol, run
from validation import validate

PILOT_DIR = RESULTS/"pilot-v1"
CIRCLE = dict(type="circle",x=400,y=360,radius=180,startMs=0,warningMs=600,durationMs=500,damage=20)


def pattern(**values):
    return dict(version=1,name="offline",attacks=[CIRCLE|values])


def saved(name):
    return read(PILOT_DIR/(name+".json"))["C"]


def request(name):
    case = next(p for p in dataset() if p["id"]==name)
    return AgentRequest(prompt=case["prompt"],difficulty=case["difficulty"],strategy="v2")


class ConstraintTests(TestCase):
    def test_fire_and_duration(self):
        spec = extract("원형 공격 1개, 600ms에 발동, 피해 지속 시간 500ms, 전체 길이 1.1초")
        self.assertEqual(check(spec,pattern())["status"],"PASS")
        bad = pattern(startMs=600)
        self.assertEqual(validate(bad)["status"],"PASS")
        r = check(spec,bad)
        self.assertEqual(r["status"],"FAIL")
        self.assertIn(dict(field="fireMs",actual=1200,expected=600,attackId=1),r["violations"])
        self.assertEqual(check(spec,pattern(durationMs=501))["status"],"FAIL")

    def test_ambiguous(self):
        for prompt in ("뭔가 멋있게", "원형 또는 도넛", "원형 100ms쯤"):
            self.assertEqual(check(extract(prompt),pattern())["status"],"UNKNOWN")

    def test_preference_and_flexible(self):
        spec = extract("원형 공격 1개, 반경 80px 조정 가능, 가능하면 낮은 피해")
        self.assertTrue(spec["preferences"])
        self.assertTrue(spec["adjustable"])
        self.assertEqual(check(spec,pattern())["status"],"PASS")

    def test_proof_boundary(self):
        for radius, expected in [(133,False),(134,True),(135,True)]:
            s = extract(f"(400,360)에서 반경 {radius}px 원을 600ms에 발동")
            self.assertEqual(bool(conflict(s)),expected)
        self.assertIsNone(conflict(extract("원형 공격 반경 180px")))

    def test_search_not_proof(self):
        spec = extract("원형 공격 1개")
        r = search(pattern(),validate(pattern()),spec,"normal",seconds=0)
        self.assertTrue(r["timeLimited"])
        self.assertEqual(r["state"],"NO_FEASIBLE_CANDIDATE")
        self.assertIsNone(conflict(spec))
        r = search(pattern(),validate(pattern()),spec,"normal",limit=1)
        self.assertEqual(r["tested"],1)
        self.assertEqual(r["best"][0]["status"],"PASS")

    def test_one_tick_can_help(self):
        p = pattern(warningMs=599, x=100)
        q = pattern(warningMs=600, x=100)
        self.assertEqual(validate(q)["status"],"PASS")
        self.assertFalse(stagnates(validate(p),validate(q),diff(p,q)))

    def test_locked_attributes_and_timing(self):
        spec = extract("원형 공격 1개, 반경 180px, 예고 600ms, 600ms에 발동, 피해 지속 시간 500ms")
        self.assertEqual(check(spec,pattern())["status"],"PASS")
        s = search(pattern(),validate(pattern()),spec,"normal")
        for candidate in s["best"]:
            self.assertTrue(all(d["field"] in ("x","y") for d in candidate["changes"]))
            self.assertEqual(check(spec,candidate["pattern"])["status"],"PASS")

    def test_order_and_overlap(self):
        spec = extract("원형과 직선을 겹쳐 줘. 총 2개")
        p = pattern()
        p["attacks"].append(dict(type="line",startMs=499,warningMs=600,durationMs=100,
                                  length=160,width=40,x=0,y=0,damage=10,direction=0))
        self.assertEqual(check(spec,p)["status"],"PASS")
        p["attacks"][1]["startMs"] = 500
        self.assertEqual(check(spec,p)["status"],"FAIL")
        p["attacks"][1]["startMs"] = 499
        p["attacks"].reverse()
        self.assertEqual(check(spec,p)["status"],"FAIL")

    @skipUnless(PILOT_DIR.exists(),"Local pilot-v1 artifacts unavailable")
    def test_saved_regressions(self):
        for name in ("E01","N06","H07"):
            original = saved(name)["initial"]
            spec = extract(request(name).prompt)
            self.assertEqual(check(spec,original)["status"],"FAIL" if name=="N06" else "PASS")
        h = saved("H07")
        a,b = h["attempts"][-2:]
        self.assertTrue(stagnates(a["validation"],b["validation"],b["changes"]))
        self.assertEqual(check(spec,b["after"])["status"],"FAIL")
        before = deepcopy(original)
        candidates = search(original,h["attempts"][0]["validation"],spec,"hard")
        self.assertEqual(original,before)
        self.assertEqual(candidates["state"],"FOUND")
        best = candidates["best"][0]["pattern"]
        self.assertEqual(check(spec,best)["status"],"PASS")
        self.assertEqual(validate(best,"hard")["status"],"PASS")
        self.assertEqual(best["attacks"][0]["radius"],500)
        self.assertEqual(best["attacks"][1]["width"],160)


class V2Tests(IsolatedAsyncioTestCase):
    def setUp(self):
        guard = patch("agent.settings",return_value=("mock",None,None))
        guard.start()
        self.addCleanup(guard.stop)

    async def test_conflict_api(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as client:
            result = await client.post("/api/generate-and-repair",json=request("N06").model_dump())
            r = result.json()
            self.assertEqual(r["state"],"CONSTRAINT_CONFLICT")
            self.assertEqual(r["status"],"FAIL")
            self.assertEqual(r["repairCount"],0)
            self.assertEqual(r["conflict"]["maxDistancePx"],144)
            self.assertTrue(r["conflict"]["approvalRequired"])

    async def test_reject_requirement_break(self):
        req = AgentRequest(prompt="반경 180px 원형 공격 1개",difficulty="normal",strategy="v2")
        with patch("agent.propose", side_effect=[(pattern(),None),(pattern(radius=80),None),
                                                 (pattern(startMs=900),None)]):
            r = [e async for e in events(req)][-1]
        self.assertEqual(r["attempts"][1]["validation"]["status"],"PASS")
        self.assertEqual(r["attempts"][1]["rejection"],"REQUIREMENTS")
        self.assertEqual(r["state"],"SUCCESS")
        self.assertEqual(r["final"]["attacks"][0]["radius"],180)

    async def test_repeated_stagnation(self):
        req = AgentRequest(prompt="원형 공격 1개",difficulty="normal",strategy="v2")
        with patch("agent.propose", side_effect=[(pattern(startMs=i),None) for i in range(3)]):
            r = [e async for e in events(req)][-1]
        self.assertEqual(r["reason"],"STAGNATION")
        self.assertNotEqual(r["status"],"PASS")

    async def test_unknown(self):
        req = AgentRequest(prompt="원형 또는 도넛",difficulty="normal",strategy="v2")
        self.assertEqual([e async for e in events(req)][-1]["state"],"UNKNOWN")

    @skipUnless(PILOT_DIR.exists(),"Local pilot-v1 artifacts unavailable")
    async def test_pilot_replay_without_model(self):
        cases = [p for p in dataset() if p["id"] in PILOT]
        fixtures = {p["prompt"]:saved(p["id"])["initial"] for p in cases}
        with TemporaryDirectory() as folder, patch("agent.mock_initial",side_effect=lambda r:fixtures[r.prompt]), \
                patch("agent.request_output") as external:
            path = Path(folder)
            spec = protocol(cases,"mock",None,False,"v2")
            for _ in range(2):
                self.assertEqual(await run(path,cases,spec,False,9),"COMPLETE")
            self.assertEqual(read(path/"manifest.json")["reserved"],4)
            self.assertEqual(read(path/"N06.json")["C"]["state"],"CONSTRAINT_CONFLICT")
            self.assertEqual(read(path/"H07.json")["C"]["attempts"][1]["requirements"]["status"],"PASS")
            external.assert_not_called()

    @skipUnless(PILOT_DIR.exists(),"Local pilot-v1 artifacts unavailable")
    async def test_verified_suggestions_in_prompt(self):
        initial = saved("H07")["initial"]
        async def respond(key,model,payload,instructions,*args):
            body = json.loads(payload)
            self.assertNotIn("fields",body)
            self.assertNotIn("group",body)
            self.assertIn("startMs + warningMs",instructions)
            if "history" in body:
                winner = body["search"]["best"][0]
                self.assertEqual(winner["status"],"PASS")
                data = dict(pattern=winner["pattern"],explanation="offline")
            else:
                data = initial
            return SimpleNamespace(status="completed",output_text=json.dumps(data))
        with patch("agent.settings",return_value=("openai",None,"offline")), \
                patch("agent.request_output",AsyncMock(side_effect=respond)) as sdk:
            r = [e async for e in events(request("H07"))][-1]
        self.assertEqual(sdk.await_count,2)
        self.assertEqual(r["state"],"SUCCESS")
        self.assertEqual(r["attempts"][1]["validation"]["status"],"PASS")
        self.assertEqual(r["attempts"][1]["requirements"]["status"],"PASS")
