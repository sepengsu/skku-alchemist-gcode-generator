"""LLM이 부탁을 읽고 배치를 정하는 성균관대 Agent 시험. LLM은 대역이고 계산과 검사는 실제 코드입니다."""
import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx

from skku import designer
from skku.contracts import SlotPlan, SlotRequest
from skku.executor import SkkuA2AExecutor
from skku.runtime.config import LlmConfig
from skku.runtime.llm import Llm, LlmError
from skku.worker import llm_settings


JOB = {"tool_diameter_mm": 2, "slot_count": 2, "depth_mm": 1, "feed_rate_mm_min": 300, "spindle_speed_rpm": 12000, "step_down_mm": 0.2}


def ask(message="구멍을 사이에 두고 하나씩 부탁드립니다.", **job) -> SlotRequest:
    return SlotRequest(request_id="R", global_task_id="T", message=message, input={**JOB, **job})


def place(**chosen):
    return {"content": None, "tool_calls": [{"id": "call", "type": "function", "function": {"name": "place_slots", "arguments": json.dumps(chosen)}}]}


class Model:
    """정해 둔 답을 차례로 하는 LLM 대역"""

    ready, model = True, "test"

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    async def ask(self, messages, tools):
        self.asked.append((json.loads(json.dumps(messages)), tools))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


class DesignerTests(unittest.IsolatedAsyncioTestCase):
    async def test_reads_the_request_decides_and_answers_in_its_own_words(self):
        model = Model(place(pitch_mm=30, center_x_mm=75), {"content": " 구멍 양쪽에 하나씩 놓았습니다. "})
        plan = await designer.answer(model, ask())
        self.assertEqual((plan.possible, [slot[0] for slot in plan.slots], plan.by, plan.message), (True, [60, 90], "LLM", "구멍 양쪽에 하나씩 놓았습니다."))
        self.assertTrue({"pitch_mm", "center_x_mm"} <= set(plan.decided))  # 성균관대가 정한 값으로 화면에 나옵니다.
        self.assertIn("4~65.5 또는 84.5~112.5", model.asked[0][0][0]["content"])
        self.assertIn("구멍을 사이에 두고", model.asked[0][0][1]["content"])

    async def test_cannot_change_what_is_already_decided(self):
        model = Model(place(depth_mm=5, slot_count=9, pitch_mm=30, center_x_mm=60), {"content": "만들었습니다."})
        plan = await designer.answer(model, ask(pitch_mm=20))
        self.assertEqual((plan.input.depth_mm, plan.input.slot_count, plan.input.pitch_mm), (1, 2, 20))
        self.assertNotIn("pitch_mm", model.asked[0][1][0]["function"]["parameters"]["properties"])

    async def test_decides_the_passes_only_when_nobody_did(self):
        for fixed, expected in ((None, 1), (0.2, 0.2)):
            plan = await designer.answer(Model(place(step_down_mm=1), {"content": "깎습니다."}), ask(step_down_mm=fixed))
            self.assertEqual((plan.input.step_down_mm, "step_down_mm" in plan.decided), (expected, fixed is None))

    async def test_fixes_its_own_choice_when_it_does_not_fit(self):
        model = Model(place(center_x_mm=75), place(center_x_mm=40), {"content": "40 mm에 놓았습니다."})
        plan = await designer.answer(model, ask(slot_count=1))
        self.assertEqual((plan.possible, plan.slots[0][0]), (True, 40))
        self.assertFalse(json.loads(model.asked[1][0][-1]["content"])["possible"])

    async def test_says_what_would_work_when_the_request_itself_is_impossible(self):
        plan = await designer.answer(Model(place(), {"content": "105 mm까지 됩니다."}), ask(length_mm=120, direction="y"))
        self.assertEqual((plan.possible, plan.gcode, plan.suggestion, plan.message), (False, "", {"length_mm": 105}, "105 mm까지 됩니다."))

    async def test_still_answers_when_the_model_does_not(self):
        async def forever(messages, tools):
            await asyncio.sleep(5)

        with patch.object(designer, "PATIENCE", 0.05):
            for model in (None, SimpleNamespace(ready=False), Model(LlmError("402")), SimpleNamespace(ready=True, ask=forever)):
                plan = await designer.answer(model, ask())
                self.assertEqual((plan.possible, plan.by), (True, "계산"))
        silent = Model()
        self.assertEqual((await designer.answer(silent, ask(message=""))).by, "계산")  # 부탁의 말이 없으면 LLM을 부르지 않습니다.
        self.assertEqual(silent.asked, [])

    async def test_model_calls_are_short_and_carry_the_key_only_in_the_header(self):
        seen = []

        def reply(request):
            seen.append((request.headers["authorization"], json.loads(request.content)))
            return httpx.Response(200, json={"choices": [{"message": {"content": "네"}}]})

        llm = Llm(LlmConfig(key="secret-key"))
        async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as llm.client:
            self.assertEqual((await llm.ask([], []))["content"], "네")
        self.assertEqual((seen[0][0], seen[0][1]["max_tokens"], "secret-key" in json.dumps(seen[0][1])), ("Bearer secret-key", 4000, False))

    def test_key_follows_the_provider_and_is_optional(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {}, clear=True):
            env = Path(folder) / "site.env"
            env.write_text("KAFKA_BOOTSTRAP_SERVERS=b:1\n", encoding="utf-8")
            self.assertFalse(Llm(llm_settings(env)).ready)
            env.write_text("SKKU_LLM_MODEL=openai:some-model\nOPENROUTER_API_KEY=no\nOPENAI_API_KEY=yes\n", encoding="utf-8")
            llm = Llm(llm_settings(env))
            self.assertEqual((llm.ready, llm.model, llm.key), (True, "some-model", "yes"))

    def test_an_older_supervisor_gets_only_the_fields_it_knows(self):
        plan = designer.plan_slots(ask())
        old = {key: value for key, value in ask().model_dump(mode="json").items() if key != "message"}
        for payload, new in ((old, False), (ask().model_dump(mode="json"), True)):
            sent = SkkuA2AExecutor._for_requester(payload, plan)
            self.assertEqual(("names" in sent, "by" in sent, "holes" in sent["input"]["specimen"]), (new, new, new))
        SlotPlan.model_validate({**plan.model_dump(mode="json"), "나중에 생길 칸": 1})  # 앞으로 칸이 늘어도 받는 쪽이 거절하지 않습니다.


if __name__ == "__main__":
    unittest.main()
