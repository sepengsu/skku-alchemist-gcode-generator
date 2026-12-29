# SKKU Alchemist G-code Generator

성균관대 PC에서 실행하는 독립 A2A 워커입니다. [Twinverse Supervisor](https://github.com/sepengsu/twinverse-integration-demo/tree/unist-gcode)가 AWS Kafka로 보낸 요청을 받아 슬롯 G-code 또는 표면 경로를 만듭니다. 슬롯은 Claude Sonnet 5.6이 부탁의 말을 읽고 홈을 어떻게 놓을지 정하면, 프로그램이 좌표를 계산하고 다시 읽어 검사합니다. 실행 모드는 `plan_only`이며 워커가 장비를 구동하지 않습니다.

## 설치

Python 3.12, uv, Git을 준비하고 이 저장소만 내려받습니다.

```sh
git clone https://github.com/sepengsu/skku-alchemist-gcode-generator.git
cd skku-alchemist-gcode-generator
```

Windows PowerShell에서 `.\demo.cmd setup`을 실행합니다. Ubuntu에서는 다음 명령을 사용합니다.

```sh
uv sync --frozen --python 3.12
test -f site.env || cp site.env.example site.env
```

저장소 루트의 `site.env`에 메인 담당자가 공유한 브로커 주소와 포트, 성균관대 PC에서 쓸 OpenRouter 키를 입력합니다. 메인 PC의 환경 파일을 통째로 복사하지 마세요. 운영체제 환경 변수가 파일보다 우선합니다.

```dotenv
KAFKA_BOOTSTRAP_SERVERS=<호스트>:<포트>
OPENROUTER_API_KEY=<성균관대 PC의 OpenRouter 키>
```

키가 없거나 모델이 40초 안에 답하지 않으면 LLM 없이 정해 둔 방식으로 계산해 답합니다. 다른 모델은 `SKKU_LLM_MODEL=제공자:모델명`과 그 제공자의 키로 지정합니다.

## 실행

| 단계 | Windows PowerShell | Ubuntu |
| --- | --- | --- |
| 파일과 설정 검사 | `.\demo.cmd aws check` | `uv run --frozen skku-worker --check` |
| 워커 시작 | `.\demo.cmd aws skku` | `uv run --frozen skku-worker` |
| 테스트 | `uv run --frozen python -m unittest discover -s tests` | `uv run --frozen python -m unittest discover -s tests` |

`--check`는 Kafka에 접속하지 않습니다. 워커를 시작하고 `Kafka 서버에 연결됐습니다: a2a.skku_path.request`가 출력되면 메인 PC에서 `.\demo.cmd aws ping`으로 `skku_robot` 응답을 확인합니다. 워커는 한 개만 실행하세요. 종료는 Ctrl+C입니다.

## 입력부터 결과까지

| 구분 | 값 |
| --- | --- |
| Agent ID | `skku_robot` |
| 요청 토픽 | `a2a.skku_path.request` |
| 공통 응답 토픽 | `a2a.supervisor.reply` |
| 슬롯 가공 | `slot_milling` → `slot_plan`. `message`는 부탁과 답의 말입니다. 결과에는 가공용 `gcode`, 시험용 `lifted_gcode`, 파일 이름, 슬롯 좌표, 측정값이 있습니다. |
| 표면 가공 | `surface_path_planning` → `surface_path`. 경로점 `targets[]`과 예상 시간을 포함합니다. |

두 기능은 동일한 A2A 처리기를 사용합니다. 이 프로젝트의 Kafka 전송 방식은 요청의 A2A Message와 응답의 A2A Task를 JSON에 담고 `global_task_id`, `request_id`, `correlation_id`로 대응시킵니다. SKKU PC에 HTTP 포트를 열거나 Supervisor, CAU, UNIST를 설치할 필요가 없습니다.

표면 경로 CSV를 사용할 때만 SKKU PC의 `site.env`에 `SKKU_PATH_FILE=path.csv`를 지정합니다. 상대 경로는 설정 파일 기준이고 내용은 작업 원점 기준 x, y, z(mm)입니다. 슬롯 G-code에는 이 파일을 사용하지 않습니다.

## 홈을 놓는 방식

2026-12-29에 UNIST에서 실제로 깎은 G-code(O4001)를 따릅니다. X는 갠트리(M62), Y는 로봇팔(M60), 높이는 갠트리가 움직이고 한 번에 한 축만 갑니다. 길이를 정하지 않으면 판을 좌우로 끝까지 가로지릅니다.

- LLM은 방향, 길이, 간격, 자리와 몇 번에 나눠 깎을지를 정합니다. Supervisor가 숫자로 정한 값은 바꾸지 못합니다.
- 되도록 적은 횟수로 깎아 빨리 끝내라는 방향과 실제로 잘 깎은 예(홈 3개, 깊이 0.1 mm를 한 번에, 2분)를 [지시문](src/skku/designer.py)에 적어 두었습니다. 강제하지는 않습니다.
- 고정용 구멍과 3 mm 넘게 띄우고, 갠트리가 가 본 X 112.5 mm까지만 씁니다. 홈은 모두 같은 간격이고 서로 나란합니다.
- 만든 G-code를 다시 읽어 개수, 폭, 깊이, 간격이 요청과 다르면 내보내지 않습니다. 실제로 깎아 본 0.1 mm보다 한 번에 깊게 깎으면 `notes`로 알립니다.
- 바이스와 부딪히는지, 절삭력으로 공구가 휘는지는 계산하지 않습니다. 결과의 `notes`에 사람이 확인할 것을 적습니다.

## 연동 확인

메인 대시보드에서 슬롯을 요청한 뒤 통신 기록의 `Supervisor → SKKU`와 `SKKU → Supervisor`가 모두 Kafka인지 확인합니다. 예시 입력은 슬롯 3개, 깊이 1 mm, 공구 지름 6 mm, 회당 절입 0.25 mm입니다. 소프트웨어 검증용 예시로, 장비 운전 조건을 보증하지 않습니다.

워커가 꺼진 동안 들어온 요청은 재생하지 않습니다. 응답이 없으면 브로커, 요청 토픽, 워커 실행 상태를 차례로 확인하고 재요청하세요. 여러 워커를 같은 토픽에 연결하면 요청이 중복 처리될 수 있습니다.

이 프로젝트는 [기존 SKKU 구현](https://github.com/sepengsu/twinverse-integration-demo/tree/b08baaf748229b01d04e922c1432595c54f54f6a/src/skku)을 분리한 저장소입니다. [코드 구성](src/skku/README.md)과 [메인 PC 연동 가이드](https://github.com/sepengsu/twinverse-integration-demo/wiki/SKKU-Integration)를 참고하세요.
