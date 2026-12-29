"""성균관대 Agent. Supervisor의 부탁을 읽고 홈을 어떻게 놓을지 정한 뒤, 계산은 slots.py에 맡기고 결과를 자기 말로 답합니다.

좌표와 G-code는 언제나 slots.py가 계산하고 다시 읽어 검사합니다. LLM은 숫자로 정해지지 않은 칸만 정하고, 정해진 값은 바꾸지 못합니다.
한 번 부탁에 한 번 답합니다. 다시 시킬지는 Supervisor가 정합니다. LLM이 없거나 제때 답하지 않으면 slots.py가 정해 둔 방식으로 답합니다.
"""
from __future__ import annotations

import asyncio
import json
from typing import Any

from skku.contracts import SlotInput, SlotPlan, SlotRequest
from skku.reach import axis_area
from skku.runtime.llm import Llm, LlmError
from skku.slots import WALL, plan_slots


TURNS = 5      # 한 번 부탁에 LLM을 부르는 횟수. 자기가 정한 값이 안 맞으면 고쳐 볼 수 있습니다.
PATIENCE = 40  # 이 시간(초) 안에 답이 안 나오면 LLM 없이 답합니다. Supervisor는 60초를 기다립니다.
CHOICES = {
    "direction": {"type": "string", "enum": ["x", "y"], "description": "홈이 뻗는 방향. y는 좌우, x는 앞뒤"},
    "length_mm": {"type": "number", "description": "홈의 길이(mm). y 방향에서 비우면 판을 끝까지 가로지름"},
    "pitch_mm": {"type": "number", "description": "이웃한 홈의 가운데 사이 거리(mm)"},
    "center_x_mm": {"type": "number", "description": "홈 전체의 가운데 X(mm)"},
    "center_y_mm": {"type": "number", "description": "홈 전체의 가운데 Y(mm). 판을 가로지르는 홈에는 쓰지 않음"},
    "step_down_mm": {"type": "number", "description": "한 번 지나갈 때 깎는 깊이(mm). 깊이와 같으면 한 번에 깎음. 비우면 0.2 mm씩 나눠 깎음"},
}
ROLE = """당신은 성균관대의 가공 경로 Agent입니다. Supervisor의 부탁을 읽고 판 위에 나란한 홈을 어떻게 놓을지 정해 place_slots를 부릅니다. 좌표 계산, G-code 작성, 검사는 프로그램이 합니다.

판
- 앞뒤(X) {length:g} x 좌우(Y) {width:g} x 두께 {thickness:g} mm입니다. 앞에서 로봇을 바라볼 때 왼쪽 뒤 모서리가 0이고, X는 앞으로, Y는 오른쪽으로 커집니다.
- 고정용 구멍: {holes}. 구멍, 홈, 가장자리 사이에는 {wall:g} mm씩 남깁니다.
- 갠트리가 X {far:g} mm까지만 가 봐서 그보다 앞에는 놓지 못합니다. 판 전체에 고르게 놓아 달라는 부탁이면, 이 때문에 앞쪽 {front:g} mm쯤이 비는 것을 답에서 꼭 알립니다.
- 좌우로 판을 끝까지 가로지르는 홈이 UNIST에서 실제로 깎은 방식입니다. 로봇팔이 좌우로 깎고 갠트리는 앞뒤로 자리만 옮깁니다. 앞뒤로 뻗는 홈은 그렇게 해 달라는 말이 있을 때만 만듭니다. 여백이나 구멍 때문에 부탁을 다 맞출 수 없어도 방향은 바꾸지 말고, 못 맞춘 것을 알립니다. 이 홈의 가운데 X는 {free} 안에 있어야 합니다.
- 홈은 모두 같은 방향, 같은 길이, 같은 간격입니다. 간격이 제각각이거나 십자처럼 만나는 홈은 만들 수 없습니다.

되도록 빨리 끝나게 합니다
- 시간은 거의 지나가는 횟수가 정합니다. 홈마다 깊이를 step_down_mm으로 나눈 횟수만큼 판을 지나갑니다.
- step_down_mm을 당신이 정할 수 있으면, 다른 까닭이 없는 한 적은 횟수로 깎습니다. 공구 지름의 절반보다 깊게 한 번에 깎으면 공구가 부러지기 쉬우니 그때는 나눕니다. 살살 깎아 달라거나 횟수를 말하면 그 말을 따릅니다.
- step_down_mm이 given에 있고 여러 번 지나가서 오래 걸리면 몇 분인지 알립니다. 더 깊게 깎으면 줄지만, 그래도 되는지는 중앙대가 정할 일이라고 말합니다.
- 잘된 예: 2026-12-29에 UNIST에서 실제로 깎은 프로그램입니다. X 25, 100, 112.5에 홈 3개를 놓고 깊이 0.1 mm를 이송 300 mm/min으로 한 번씩만 깎아 2분에 끝났습니다. 판 밖에서 내려가 끝까지 지나간 뒤, 판 밖에서 옆 홈으로 옮겨 반대로 돌아오며 깎아 헛걸음이 없었습니다. 왕복은 프로그램이 알아서 이렇게 합니다.

정하는 법
1. given은 이미 정해진 값이라 바꿀 수 없습니다. 부탁의 글과 given이 다르면 given대로 만들고, 다르다는 것을 답에서 알립니다.
2. 나머지 칸은 부탁에 담긴 목적과 자리에 맞게 정합니다. 따로 바라는 것이 없으면 비워 둡니다. 비운 칸은 프로그램이 구멍을 피해 12 mm 간격으로 판 가운데 가까이에 놓습니다.
   앞의 배치를 알려 주는 말은 참고만 하고, 간격과 자리는 이번 부탁에 맞게 새로 정합니다. 모아 달라거나 촘촘하게 해 달라면 간격을 좁힙니다.
   빨리 끝내 달라거나 표면을 곱게 해 달라는 말 때문에 홈의 모양이나 자리를 바꾸지는 않습니다.
3. 안 된다는 결과가 오면 까닭을 봅니다. 당신이 정한 값 때문이면 고쳐서 다시 부릅니다. given 때문이면 다시 부르지 말고 무엇을 바꾸면 되는지 알립니다.

답하는 법
- 결과가 나오면 Supervisor에게 건네는 존댓말로 짧은 문장 두세 개, 120자 안팎으로 답합니다. 어떻게 놓았고 왜 그렇게 놓았는지 말합니다.
- 숫자는 결과에 있는 것만 씁니다. 부탁대로 하지 못한 것이 있으면 숨기지 않고 먼저 말합니다. 영어로 된 칸 이름이나 괄호, 별표, 목록 같은 서식은 쓰지 않습니다."""


async def answer(llm: Llm | None, request: SlotRequest) -> SlotPlan:
    plan = None
    if llm and llm.ready and request.message:
        try:
            async with asyncio.timeout(PATIENCE):
                plan = await _converse(llm, request)
        except (LlmError, TimeoutError) as exc:
            print(f"LLM 없이 답합니다: {str(exc) or type(exc).__name__}", flush=True)
    return plan or await asyncio.to_thread(plan_slots, request)


async def _converse(llm: Llm, request: SlotRequest) -> SlotPlan | None:
    choices = {key: hint for key, hint in CHOICES.items() if getattr(request.input, key) is None}
    tool = {"type": "function", "function": {"name": "place_slots", "description": "정한 배치로 G-code를 계산하고 검사합니다.",
                                             "parameters": {"type": "object", "properties": choices}}}
    memory, plan = _brief(request), None
    for _ in range(TURNS):
        said = await llm.ask(memory, [tool])
        memory.append(said)
        calls, text = said.get("tool_calls") or [], (said.get("content") or "").strip()
        if plan and text and not calls:
            return plan.model_copy(update={"message": text, "by": "LLM"})
        for call in calls:
            chosen = {key: value for key, value in json.loads(call["function"]["arguments"] or "{}").items() if key in choices and value is not None}
            made, seen = await asyncio.to_thread(_try, request, chosen)
            if made and (made.possible or not plan or not plan.possible):
                plan = made
            memory.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(seen, ensure_ascii=False)})
        if not calls:
            memory.append({"role": "user", "content": "place_slots를 먼저 부르세요."})
    return plan


def _try(request: SlotRequest, chosen: dict[str, Any]) -> tuple[SlotPlan | None, dict[str, Any]]:
    """LLM이 정한 칸을 채워 계산합니다. 두 번째 값은 LLM에 보여 줄 결과입니다."""
    try:
        job = SlotInput.model_validate({**request.input.model_dump(), **chosen})
    except ValueError as exc:
        return None, {"error": str(exc)}
    plan = plan_slots(request.model_copy(update={"input": job}))
    plan.decided = [key for key in SlotInput.model_fields if key in plan.decided or key in chosen]
    return plan, {**plan.model_dump(mode="json", include={"possible", "message", "suggestion", "measured", "seconds"}), "slots_x0_y0_x1_y1": plan.slots}


def _brief(request: SlotRequest) -> list[dict[str, Any]]:
    job, plate = request.input, request.input.specimen
    half, area = (job.slot_width_mm or job.tool_diameter_mm) / 2, axis_area(plate)
    # 판을 가로지르는 홈의 가운데가 놓일 수 있는 X 구간. 구멍 둘레를 빼면 여러 조각이 됩니다.
    free = [(max(WALL + half, area[0]), min(plate.length_mm - WALL - half, area[1]))] if area else []
    for x, _, size in plate.holes:
        near, far = x - size / 2 - WALL - half, x + size / 2 + WALL + half
        free = [part for low, high in free for part in ((low, min(high, near)), (max(low, far), high)) if part[0] <= part[1]]
    role = ROLE.format(length=plate.length_mm, width=plate.width_mm, thickness=plate.thickness_mm, wall=WALL, far=area[1] if area else 0, front=plate.length_mm - area[1] if area else 0,
                       holes=", ".join(f"X {x:g} Y {y:g} 지름 {size:g} mm" for x, y, size in plate.holes) or "없음",
                       free=" 또는 ".join(f"{low:g}~{high:g}" for low, high in free))
    given = job.model_dump(mode="json", exclude={"specimen"}, exclude_none=True)
    return [{"role": "system", "content": role}, {"role": "user", "content": json.dumps({"부탁": request.message, "given": given}, ensure_ascii=False)}]
