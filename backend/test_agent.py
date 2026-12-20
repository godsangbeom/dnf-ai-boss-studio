import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from fastapi import HTTPException
from openai import AsyncOpenAI

from agent import AgentRequest, events
from main import app
from repair import mock_initial

REQUEST = AgentRequest(prompt="원형 충격파", difficulty="normal")
URL = "/api/generate-and-repair"


def circle(radius):
    p = mock_initial(REQUEST)
    p["attacks"][0]["radius"] = radius
    return p


async def collect(request=REQUEST):
    return [e async for e in events(request)]


class AgentTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        env = patch.dict(os.environ, GENERATION_MODE="mock")
        env.start()
        self.addCleanup(env.stop)

    async def sequence(self, *patterns):
        with patch("agent.propose", AsyncMock(side_effect=[(p, None) for p in patterns])) as model:
            result = (await collect())[-1]
            self.assertEqual(model.await_count, len(patterns))
            return result

    async def test_pass_initial(self):
        result = await self.sequence(circle(80))
        self.assertEqual((result["state"], result["repairCount"]), ("SUCCESS", 0))

    async def test_mock_loop(self):
        stream = await collect()
        self.assertEqual([e["state"] for e in stream],
                         ["GENERATING", "VALIDATING", "VALIDATED", "REPAIRING", "VALIDATING", "VALIDATED", "SUCCESS"])
        r = stream[-1]
        first, second = r["attempts"]
        self.assertEqual(r["llmCalls"], 0)
        self.assertEqual(r["baseline"]["status"], "FAIL")
        self.assertEqual(first["validation"]["failureTimeMs"], 600)
        self.assertEqual(second["validation"]["status"], "PASS")
        self.assertEqual(first["after"], second["before"])
        self.assertEqual(second["changes"], [dict(attackId=1, field="radius", before=180, after=80)])
        self.assertTrue(second["intent"]["preserved"])
        self.assertIsNone(second["tokens"])
        self.assertIsNone(second["llmMs"])
        self.assertGreater(second["cumulativeMs"], 0)

    async def test_simple(self):
        simple = (await collect(REQUEST.model_copy(update={"mode": "simple"})))[-1]
        agent = (await collect())[-1]
        self.assertEqual(simple["initial"], agent["initial"])
        self.assertEqual(simple["reason"], "SIMPLE_ONLY")
        self.assertEqual(simple["repairCount"], 0)

    async def test_multiple_repairs(self):
        r = await self.sequence(circle(200), circle(180), circle(80))
        self.assertEqual((r["state"], r["repairCount"]), ("SUCCESS", 2))

    async def test_limit(self):
        r = await self.sequence(*map(circle, [230, 220, 210, 200]))
        self.assertEqual((r["state"], r["reason"], r["repairCount"]), ("FAILED", "REPAIR_LIMIT", 3))

    async def test_cycle_ignores_name(self):
        r = await self.sequence(circle(200), circle(180), circle(200) | dict(name="rename"))
        self.assertEqual(r["reason"], "DUPLICATE")

    async def test_tracking(self):
        request = REQUEST.model_copy(update={"prompt": "추적 공격"})
        r = (await collect(request))[-1]
        self.assertEqual((r["state"], r["reason"], r["repairCount"]), ("UNKNOWN", "TRACKING", 0))
        self.assertEqual(r["final"]["attacks"][0]["type"], "tracking")
        with patch("agent.propose", return_value=(circle(80), None)):
            r = (await collect(request))[-1]
            self.assertEqual(r["reason"], "TRACKING_REQUIRED")
            self.assertIsNone(r["final"])

    async def test_deletion_zero_and_weakening(self):
        initial = circle(180)
        initial["attacks"].append(circle(80)["attacks"][0])
        weak = circle(80)
        weak["attacks"][0]["damage"] = 1
        zero = circle(80)
        zero["attacks"][0]["damage"] = 0
        r = await self.sequence(initial, circle(80), zero, weak)
        self.assertEqual([a["rejection"] for a in r["attempts"]], [None, "INTENT", "SCHEMA", "INTENT"])
        self.assertEqual(r["status"], "FAIL")
        self.assertEqual(r["final"], initial)
        self.assertEqual(r["attempts"][1]["intent"]["delta"]["count"], -1)

    async def test_malformed_and_feedback(self):
        def response(value):
            return SimpleNamespace(status="completed", output_text=value, usage=SimpleNamespace(total_tokens=42))
        outputs = [response(json.dumps(circle(180))), response("not-json"),
                   response(json.dumps(dict(pattern=circle(80), explanation="model summary")))]
        with patch("agent.settings", return_value=("openai", "unused", "test")), \
                patch("agent.request_output", AsyncMock(side_effect=outputs)) as model:
            r = (await collect())[-1]
        self.assertEqual(r["llmCalls"], 3)
        self.assertEqual(r["attempts"][1]["rejection"], "INVALID_JSON")
        self.assertEqual(r["attempts"][2]["tokens"]["total_tokens"], 42)
        self.assertEqual(r["state"], "SUCCESS")
        payload = json.loads(model.await_args_list[1].args[2])
        self.assertEqual(payload["prompt"], REQUEST.prompt)
        self.assertEqual(payload["issues"][0]["code"], "NO_PATH")
        self.assertEqual(payload["samples"][-1]["reachableRatio"], 0)
        self.assertEqual(len(json.loads(model.await_args_list[2].args[2])["history"]), 1)
        retry = json.loads(model.await_args_list[2].args[2])
        self.assertEqual(retry["issues"], payload["issues"])
        self.assertEqual(retry["history"][0]["rejection"], "INVALID_JSON")

    async def test_api_failures(self):
        for code, reason in [(504, "API_TIMEOUT"), (502, "API_ERROR")]:
            with patch("agent.settings", return_value=("openai", "unused", "test")), \
                    patch("agent.request_output", side_effect=HTTPException(code, "private")):
                r = (await collect())[-1]
            self.assertEqual((r["state"], r["reason"], r["llmCalls"]), ("ERROR", reason, 1))
            self.assertNotIn("private", json.dumps(r))

    async def test_sdk_request_shapes(self):
        calls = []

        def respond(request):
            body = json.loads(request.content)
            calls.append(body)
            schema = body["text"]["format"]["schema"]
            self.assertTrue(body["text"]["format"]["strict"])
            self.assertFalse(body["store"])
            if len(calls) == 1:
                self.assertIn("attacks", schema["properties"])
                output = circle(180)
            else:
                self.assertIn("pattern", schema["properties"])
                self.assertIn("Circle", schema["$defs"])
                self.assertEqual(json.loads(body["input"])["issues"][0]["code"], "NO_PATH")
                output = dict(pattern=circle(80), explanation="test summary")
            return httpx.Response(200, json={
                "status": "completed", "object": "response",
                "output": [{"type": "message", "role": "assistant", "content": [
                    {"type": "output_text", "text": json.dumps(output)}]}],
            })

        def sdk(**kwargs):
            return AsyncOpenAI(**kwargs, http_client=httpx.AsyncClient(transport=httpx.MockTransport(respond)))

        with patch("agent.settings", return_value=("openai", "unused", "test")), \
                patch("generation.AsyncOpenAI", side_effect=sdk):
            r = (await collect())[-1]
        self.assertEqual(r["state"], "SUCCESS")
        self.assertEqual(len(calls), 2)
        self.assertIsNone(r["attempts"][1]["tokens"])

    async def test_invalid_initial_recovers(self):
        r = await self.sequence(None, circle(80))
        self.assertIsNone(r["initial"])
        self.assertIsNone(r["attempts"][1]["intent"])
        self.assertEqual(r["state"], "SUCCESS")

    async def test_intent_boundaries(self):
        half = circle(80)
        half["attacks"][0]["damage"] = 10
        below = circle(80)
        below["attacks"][0]["damage"] = 9
        r = await self.sequence(circle(180), below, half)
        self.assertEqual(r["attempts"][1]["rejection"], "INTENT")
        self.assertEqual(r["state"], "SUCCESS")
        self.assertEqual(r["attempts"][2]["intent"]["delta"]["damage"], -10)

    async def test_total_timeout(self):
        with patch("agent.TOTAL_SECONDS", 0):
            r = (await collect())[-1]
        self.assertEqual(r["reason"], "TOTAL_TIMEOUT")

    async def test_http_and_stream(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            body = REQUEST.model_dump()
            r = await client.post(URL, json=body)
            self.assertEqual(r.json()["status"], "PASS")
            self.assertNotIn(REQUEST.prompt, r.text)
            r = await client.post(URL, json=body, headers={"Accept": "application/x-ndjson"})
            lines = [json.loads(s) for s in r.text.splitlines()]
            self.assertEqual(lines[-1]["state"], "SUCCESS")
            self.assertEqual(lines[0]["state"], "GENERATING")
            self.assertEqual((await client.post(URL, json=body | dict(mode="other"))).status_code, 422)
