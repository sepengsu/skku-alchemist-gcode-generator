"""성균관대 가공 경로 계산 시험."""

from __future__ import annotations

import math
import tempfile
import unittest
from pathlib import Path
from typing import Any

from skku.backend import PathGenerationError
from skku.surface_path import SurfacePathArtifact, SurfacePathPlanner, SurfacePathRequest


def request(**changes: Any) -> dict[str, Any]:
    return {
        "request_id": "R", "global_task_id": "T", "capability": "surface_path_planning",
        "input": {"region": {"x_min_mm": -30, "x_max_mm": 30, "y_min_mm": -15, "y_max_mm": 15}, "feed_rate_mm_min": 600, "spindle_speed_rpm": 6000, **changes},
    }


async def plan(path_file: Path | None = None, **changes: Any) -> SurfacePathArtifact:
    return await SurfacePathPlanner(path_file).plan(SurfacePathRequest.model_validate(request(**changes)))


class SurfacePathTests(unittest.IsolatedAsyncioTestCase):
    async def test_raster_covers_region_and_returns_to_safe_height(self) -> None:
        result = await plan()
        points = [target.position for target in result.targets]
        cutting = [(a, b) for a, b in zip(result.targets, result.targets[1:]) if a.role == "pass_start" and b.role == "pass_end"]
        self.assertEqual((result.pass_count, len(cutting), len(points)), (7, 7, 17))
        self.assertEqual((points[0], points[1], points[-1]), ([-30, -15, 10], [-30, -15, 0], [0, 0, 10]))
        self.assertEqual({target.position[2] for target in result.targets if target.role.startswith("pass")}, {0})
        self.assertEqual([start.position[1] for start, _ in cutting], [-15, -10, -5, 0, 5, 10, 15])
        # 한 줄마다 방향을 바꿔 높이를 올리지 않고 옆줄로 넘어갑니다.
        self.assertTrue(all(math.dist(cutting[i][1].position, cutting[i + 1][0].position) <= 5.0001 for i in range(6)))
        self.assertAlmostEqual(result.estimated_seconds, result.path_length_mm / 10, places=1)

    async def test_spacing_never_exceeds_request(self) -> None:
        for step in (4, 7, 100):
            rows = sorted({target.position[1] for target in (await plan(step_over_mm=step)).targets if target.role == "pass_start"})
            self.assertEqual((rows[0], rows[-1]), (-15, 15))
            self.assertTrue(all(b - a <= step + 1e-6 for a, b in zip(rows, rows[1:])))

    async def test_path_file_replaces_raster(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "lab_path.csv"
            path.write_text("x,y,z\n0,0,10\n0,0,0\n\n5,0,0\n", encoding="utf-8-sig")
            result = await plan(path)
            self.assertEqual((result.planner, len(result.targets), result.path_length_mm), ("file:lab_path.csv", 3, 15))
            for text in ("x,y,z\n1,2,3\n", "0,0\n1,1\n", "a,b,c\nx,y,z\n1,1,1\n"):
                path.write_text(text, encoding="utf-8")
                with self.assertRaises(PathGenerationError):
                    await plan(path)
            with self.assertRaises(PathGenerationError):
                await plan(Path(folder) / "none.csv")
