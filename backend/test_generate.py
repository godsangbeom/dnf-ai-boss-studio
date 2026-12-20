import json
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from openai import AsyncOpenAI, OpenAIError, APITimeoutError
from pydantic import ValidationError

from main import app
from pattern import Pattern

EXAMPLES = json.loads((Path(__file__).resolve().parents[1] / "frontend/src/patterns.json")
                      .read_text(encoding="utf-8"))
BODY = {"prompt": "추적 공격", "difficulty": "normal"}


class GenerateTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        env = patch.dict(os.environ, GENERATION_MODE="openai", OPENAI_API_KEY="test", OPENAI_MODEL="test")
        env.start()
        self.addCleanup(env.stop)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

    async def post(self, **kwargs):
        return await self.client.post("/api/generate", json=BODY | kwargs)

    async def test_mock_without_key(self):
        with patch.dict(os.environ, {}, clear=True), patch("generation.AsyncOpenAI") as sdk:
            damages = []
            for level in ("easy", "normal", "hard"):
                response = await self.post(difficulty=level)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["source"], "mock")
                damages.append(Pattern.model_validate(response.json()["pattern"]).attacks[0].damage)
            self.assertEqual(damages, [8, 15, 25])
            sdk.assert_not_called()

    async def test_input(self):
        for body in (dict(prompt=" "), dict(prompt="a"*1001), dict(difficulty="bad"), dict(extra=True)):
            r = await self.post(**body)
            self.assertEqual(r.status_code, 422)
            self.assertNotIn(BODY["prompt"], r.text)
        with patch.dict(os.environ, GENERATION_MODE="mock"):
            self.assertEqual((await self.post(prompt="a"*1000)).status_code, 200)

    async def test_config(self):
        for key in ("OPENAI_API_KEY", "OPENAI_MODEL", "GENERATION_MODE"):
            with patch.dict(os.environ, {key: ""}):
                self.assertEqual((await self.post()).status_code, 503)

    async def test_structured(self):
        def respond(request):
            body = json.loads(request.content)
            self.assertTrue(body["text"]["format"]["strict"])
            self.assertEqual(json.loads(body["input"]), BODY)
            return httpx.Response(200, json={
                "status": "completed", "object": "response",
                "output": [{"type": "message", "role": "assistant", "content": [
                    {"type": "output_text", "text": json.dumps(EXAMPLES[0])}]}],
            })

        http = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        with patch("generation.AsyncOpenAI", return_value=AsyncOpenAI(api_key="test", http_client=http)):
            r = await self.post()
            self.assertEqual(r.json(), {"source": "openai", "pattern": EXAMPLES[0]})

    async def test_failures(self):
        timeout = APITimeoutError(request=httpx.Request("POST", "https://example.invalid"))
        for result, code in [(timeout, 504), (OpenAIError("secret"), 502),
                             (SimpleNamespace(status="incomplete", output_text="{}"), 502),
                             *[(SimpleNamespace(status="completed", output_text=t), 502)
                               for t in ("", "broken", "{}", '{"attacks":[]}')]]:
            with patch("generation.AsyncOpenAI") as sdk:
                sdk.return_value.__aenter__.return_value.responses.create = AsyncMock(side_effect=[result])
                r = await self.post()
                self.assertEqual(r.status_code, code)
                self.assertNotIn("secret", r.text)

    async def test_cors(self):
        r = await self.client.options("/api/generate", headers={
            "Origin": "http://127.0.0.1:5173", "Access-Control-Request-Method": "POST"})
        self.assertEqual(r.status_code, 200)

    def test_schema(self):
        for p in EXAMPLES:
            self.assertEqual(Pattern.model_validate(p).model_dump(), p)
        a = dict(type="tracking", startMs=0, warningMs=100, lockMs=99, durationMs=5, damage=1, radius=1)
        Pattern(version=1, name="a"*60, attacks=[a]*64)
        for attacks in ([], [a]*65, [a | dict(lockMs=100)], [a | dict(damage=True)],
                        [a | dict(type="unknown")], [a | dict(x=1)], [a | dict(radius=1001)],
                        [dict(type="donut", x=800, y=480, radius=1, innerRadius=1,
                              startMs=0, warningMs=100, durationMs=5, damage=1)]):
            with self.assertRaises(ValidationError):
                Pattern(version=1, name="a", attacks=attacks)
