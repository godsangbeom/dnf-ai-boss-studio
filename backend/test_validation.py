import json
import unittest
from math import hypot
from pathlib import Path

import httpx

from geometry import CONTACT, SPEED, distance_to_area, first_hit
from main import app
from pathfinding import grid, neighbors
from pattern import Pattern
from validation import validate
from validation_config import MAX_BYTES, Resolution

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "shared/examples"
CIRCLE = dict(type="circle", x=400, y=360, radius=50, damage=20, startMs=0, warningMs=900, durationMs=500)


def example(name):
    return json.loads((EXAMPLES / (name+".json")).read_text(encoding="utf8"))


def pattern(*attacks):
    return dict(version=1, name="test", attacks=list(attacks))


def codes(r):
    return {e["code"] for e in r["issues"]}


class ValidatorTests(unittest.TestCase):
    def test_escape_and_replay(self):
        p = example("avoidable")
        r = validate(p)
        self.assertEqual(r["status"], "PASS")
        self.assertEqual(len(r["static"]["overlaps"]), 1)
        self.assertEqual(r["path"][-1]["timeMs"], 1800)
        self.assertTrue(r["pathExists"])
        for a, b in zip(r["path"], r["path"][1:]):
            self.assertLessEqual(hypot(a["x"]-b["x"], a["y"]-b["y"]),
                                 SPEED*(b["timeMs"]-a["timeMs"])+1e-8)
        for s in r["samples"]:
            self.assertTrue(0 < s["reachableRatio"] <= s["safeRatio"] <= 1)

    def test_full_union(self):
        r = validate(example("full-grid"))
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(codes(r), {"NO_PATH", "FULL_GRID"})
        self.assertEqual(r["failureTimeMs"], 900)
        self.assertEqual(r["attackIds"], [1, 2])
        self.assertEqual(r["samples"][-1]["safeRatio"], 0)

    def test_speed(self):
        r = validate(example("unreachable"))
        self.assertEqual(r["static"]["status"], "PASS")
        self.assertFalse(r["pathExists"])
        self.assertEqual(r["failureTimeMs"], 600)
        self.assertGreater(r["samples"][-1]["safeRatio"], 0)

    def test_difficulty(self):
        p = pattern(CIRCLE | dict(x=0, warningMs=600, durationMs=3000, damage=35))
        self.assertEqual(validate(p)["status"], "PASS")
        self.assertEqual(codes(validate(p, "easy")), {"WARNING", "DAMAGE", "DURATION"})
        self.assertIn("WARNING", codes(validate(pattern(CIRCLE | dict(warningMs=599)))))
        self.assertEqual(validate(p, "hard")["status"], "PASS")

    def test_overlap_threshold_and_end(self):
        a = CIRCLE | dict(x=0)
        self.assertIn("BURST", codes(validate(pattern(*[a]*4))))
        self.assertFalse(validate(pattern(a, a | dict(startMs=500)))["static"]["overlaps"])
        self.assertNotIn("BURST", codes(validate(pattern(*[a | dict(damage=10)]*4))))

    def test_invalid(self):
        for changes in (dict(type="laser"), dict(radius=0), dict(x=801), dict(startMs=-1),
                        dict(warningMs=True), dict(durationMs=4), dict(extra=5),
                        dict(type="donut", innerRadius=50)):
            r = validate(pattern(CIRCLE | changes))
            self.assertEqual(r["status"], "FAIL", changes)
            self.assertEqual(r["attackIds"], [1])
            self.assertIsNone(r["pathExists"])
        for p in (None, {}, pattern(), pattern({}), pattern(None), pattern(*[CIRCLE]*65)):
            self.assertEqual(validate(p)["status"], "FAIL")

    def test_edges(self):
        def distance(a, x, y):
            return distance_to_area(Pattern.model_validate(pattern(CIRCLE | a)).attacks[0])(400+x, 360+y)
        self.assertLessEqual(distance({}, 36, 48), CONTACT)
        self.assertGreater(distance({}, 61, 0), CONTACT)
        self.assertGreater(distance(dict(type="donut", innerRadius=40), 29, 0), CONTACT)
        self.assertLessEqual(distance(dict(type="sector", angle=90, direction=0), -10, 0), CONTACT)
        self.assertGreater(distance(dict(type="sector", angle=270, direction=350), -40, 0), CONTACT)

    def test_diagonal_and_bounds(self):
        cfg = Resolution()
        points = grid(cfg, 1000)
        graph = neighbors(points, cfg)
        i = points.index((400, 360))
        self.assertEqual(len(graph[i]), 8)
        self.assertEqual(len(graph[0]), 3)
        self.assertTrue(all(10 <= x <= 790 and 10 <= y <= 470 for x, y in points))
        self.assertEqual(len(neighbors(points, Resolution(step_ms=100))[i]), 4)
        diagonal = max(travel for _, _, travel in graph[i])
        self.assertAlmostEqual(diagonal, 18*2**0.5/SPEED)

    def test_crossing_between_safe_endpoints(self):
        # One-pixel rectangle, the player crosses it on a 36px edge.
        line = dict(CIRCLE, type="line", x=418, y=0, direction=90, length=480, width=1)
        del line["radius"]
        d = distance_to_area(Pattern.model_validate(pattern(line)).attacks[0])
        self.assertTrue(min(d(400, 360), d(436, 360)) > CONTACT)
        self.assertEqual(first_hit(d, (400, 360), (SPEED, 0), 150, 1, 150), 32)
        self.assertIsNone(first_hit(d, (400, 360), (SPEED, 0), 150, 1, 31))
        self.assertEqual(first_hit(d, (400, 360), (SPEED, 0), 150, 70, 74), 70)

    def test_short_attack_between_layers(self):
        p = pattern(CIRCLE | dict(radius=1000, durationMs=5, warningMs=601))
        self.assertEqual(validate(p)["failureTimeMs"], 601)

    def test_tracking(self):
        a = dict(type="tracking", lockMs=400, warningMs=900, startMs=0, damage=20, durationMs=300, radius=70)
        r = validate(pattern(a))
        self.assertEqual(r["status"], "UNKNOWN")
        self.assertIsNone(r["pathExists"])
        self.assertEqual(codes(r), {"TRACKING"})
        self.assertEqual(validate(pattern(a | dict(lockMs=900)))["status"], "FAIL")

    def test_budget(self):
        for config in (Resolution(max_states=1), Resolution(max_seconds=0), Resolution(step_ms=25)):
            r = validate(pattern(CIRCLE), config=config)
            self.assertEqual(r["status"], "UNKNOWN")
            self.assertIsNone(r["pathExists"])
        long = pattern(CIRCLE | dict(startMs=60000))
        self.assertEqual(codes(validate(long)), {"BUDGET"})

    def test_static_fail_with_path(self):
        r = validate(pattern(CIRCLE | dict(x=0, warningMs=100)))
        self.assertEqual(r["status"], "FAIL")
        self.assertTrue(r["pathExists"])
        self.assertEqual(r["issues"][0]["field"], "warningMs")

    def test_wait_and_clipped_step(self):
        r = validate(pattern(CIRCLE | dict(x=0, durationMs=5)))
        self.assertEqual(r["path"][-1]["timeMs"], 905)
        self.assertTrue(all(p["holdMs"] == 0 for p in r["path"]))


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_endpoint(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            url = "/api/validate"
            for name, status in [("avoidable", "PASS"), ("full-grid", "FAIL")]:
                r = await client.post(url+"?gridPx=12&stepMs=75", json=example(name))
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.json()["status"], status)
                self.assertEqual(r.json()["gridPx"], 12)
            self.assertEqual((await client.post(url, content=b"{")).json()["status"], "FAIL")
            self.assertEqual((await client.post(url, content=b"x"*(MAX_BYTES+1))).status_code, 413)
            self.assertEqual((await client.post(url+"?gridPx=0", json={})).status_code, 422)
            self.assertEqual((await client.post(url+"?stepMs=no", json={})).status_code, 422)
