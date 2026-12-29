"""Supervisor와 SKKU 워커가 함께 사용하는 입력과 결과 형식. 로봇 계산 코드를 불러오지 않습니다."""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import ConfigDict, Field, model_validator

from skku.models import RobotContract


Number = Annotated[float, Field(allow_inf_nan=False)]
Positive = Annotated[float, Field(gt=0, allow_inf_nan=False)]


class SurfaceRegion(RobotContract):
    """작업 원점 기준 가공 영역(mm)."""

    x_min_mm: Number
    x_max_mm: Number
    y_min_mm: Number
    y_max_mm: Number

    @model_validator(mode="after")
    def check_order(self) -> "SurfaceRegion":
        if not (self.x_min_mm < self.x_max_mm and self.y_min_mm < self.y_max_mm):
            raise ValueError("가공 영역의 최솟값은 최댓값보다 작아야 합니다.")
        return self


class SurfacePathInput(RobotContract):
    goal: str = Field(default="", exclude_if=lambda value: not value)
    part_id: str = ""
    region: SurfaceRegion
    step_over_mm: Positive = 5.0
    # 원점 높이(0)에서 왕복하고, 이동할 때는 이 높이로 올라갑니다.
    approach_height_mm: Positive = 10.0
    feed_rate_mm_min: Positive
    spindle_speed_rpm: Annotated[float, Field(ge=0, allow_inf_nan=False)] = 0.0
    # UNIST Agent에게 넘길 G-code로 만듭니다. lift_mm는 시편에서 띄우는 높이이고 0이면 시편에 닿습니다.
    gcode: bool = False
    lift_mm: Annotated[float, Field(ge=0, allow_inf_nan=False)] = 10.0


class SurfacePathRequest(RobotContract):
    schema_version: Literal["1.0"] = "1.0"
    request_id: str = Field(min_length=1)
    global_task_id: str = Field(min_length=1)
    capability: Literal["surface_path_planning"] = "surface_path_planning"
    input: SurfacePathInput
    execution_mode: Literal["plan_only"] = "plan_only"


class PathPoint(RobotContract):
    target_id: str
    role: Literal["approach", "pass_start", "pass_end", "retract", "return", "waypoint"]
    position: list[Number] = Field(min_length=3, max_length=3)


class SurfacePathArtifact(RobotContract):
    schema_version: Literal["1.0"] = "1.0"
    artifact_type: Literal["surface_path"] = "surface_path"
    request_id: str
    global_task_id: str
    plan_id: str
    path_id: str
    status: Literal["planned"] = "planned"
    execution_mode: Literal["plan_only"] = "plan_only"
    planner: str
    frame_id: Literal["work_origin"] = "work_origin"
    unit: Literal["mm"] = "mm"
    tool_direction: list[Number] = Field(default_factory=lambda: [0.0, 0.0, -1.0], min_length=3, max_length=3)
    feed_rate_mm_min: Positive
    spindle_speed_rpm: Number
    pass_count: int
    path_length_mm: Number
    estimated_seconds: Number
    targets: list[PathPoint] = Field(min_length=2)
    gcode: str = ""


class Specimen(RobotContract):
    """시편 윗면. 갠트리가 0일 때 왼쪽 위 모서리의 로봇 좌표와 크기입니다. 처음 값은 UNIST 판재이고, 모두 0일 때 공구가 그 모서리를 짚습니다."""

    x_mm: float = 768.9
    y_mm: float = -1.0
    z_mm: float = -502.247
    length_mm: float = Field(default=150.0, gt=0, le=1000)  # X 방향
    width_mm: float = Field(default=105.0, gt=0, le=1000)   # Y 방향
    thickness_mm: float = Field(default=10.0, gt=0, le=1000)
    # 고정용 구멍마다 [X, Y, 지름]. UNIST 판재를 찍은 사진에서 쟀습니다.
    holes: list[list[float]] = [[75.0, 10.0, 11.0], [75.0, 95.0, 11.0]]


class SlotInput(RobotContract):
    """슬롯 조건(mm). 비운 칸은 성균관대가 정합니다. 길이는 양 끝의 둥근 부분까지이고, direction은 뻗는 방향으로 x는 앞뒤, y는 좌우입니다.

    길이가 판의 폭과 같으면 좌우로 가로지르는 홈입니다. center는 슬롯 전체의 가운데를 둘 자리이고, 비우면 판 가운데에 가장 가까운 곳에 둡니다.
    """

    tool_diameter_mm: Annotated[Positive, Field(le=20)]
    slot_count: int = Field(ge=1, le=50)
    depth_mm: Positive
    feed_rate_mm_min: Positive
    spindle_speed_rpm: Positive
    step_down_mm: Positive | None = None
    slot_width_mm: Positive | None = None
    length_mm: Positive | None = None
    pitch_mm: Positive | None = None
    direction: Literal["x", "y"] | None = None
    center_x_mm: Positive | None = None
    center_y_mm: Positive | None = None
    specimen: Specimen = Field(default_factory=Specimen)


class SlotRequest(RobotContract):
    schema_version: Literal["1.0"] = "1.0"
    request_id: str = Field(min_length=1)
    global_task_id: str = Field(min_length=1)
    capability: Literal["slot_milling"] = "slot_milling"
    message: str = ""  # Supervisor가 건넨 말. LLM이 있으면 designer.py가 읽고 배치를 정합니다.
    input: SlotInput
    execution_mode: Literal["plan_only"] = "plan_only"


class SlotPlan(RobotContract):
    model_config = ConfigDict(extra="ignore")  # 두 PC를 따로 업데이트해도 새 칸 때문에 답을 거절하지 않습니다.

    schema_version: Literal["1.0"] = "1.0"
    artifact_type: Literal["slot_plan"] = "slot_plan"
    request_id: str
    global_task_id: str
    plan_id: str
    possible: bool
    message: str                                                      # Supervisor에게 하는 답
    by: Literal["LLM", "계산"] = "계산"                                # 그 답을 누가 썼는지
    suggestion: dict[str, float | str] = Field(default_factory=dict)  # 이 값으로 바꾸면 만들 수 있습니다
    input: SlotInput                                                  # 빈칸을 채운 조건
    decided: list[str] = Field(default_factory=list)                  # 성균관대가 채운 칸
    notes: list[str] = Field(default_factory=list)                    # 사람이 확인할 것
    measured: dict[str, float] = Field(default_factory=dict)          # 다 만든 G-code를 다시 읽어 잰 값
    slots: list[list[float]] = Field(default_factory=list)            # 슬롯마다 가운데 선 [X0, Y0, X1, Y1]
    outline: list[list[float]] = Field(default_factory=list)          # 공구가 갈 수 있는 곳. Y마다 [Y, 시작하는 X, 끝나는 X]
    seconds: float = 0.0
    joint_margin_deg: float | None = None
    gcode: str = ""
    lifted_gcode: str = ""                                            # 같은 경로를 LIFT만큼 올린 시험용
    names: dict[str, str] = Field(default_factory=dict)               # 파일 이름. lifted는 시험용, real은 가공용
