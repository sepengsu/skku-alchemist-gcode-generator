# SKKU Alchemist G-code Generator

성균관대 PC에서 실행하는 독립 A2A 워커입니다. [Twinverse Supervisor](https://github.com/sepengsu/twinverse-integration-demo/tree/jaewon-integration)가 AWS Kafka로 보낸 요청을 받아 슬롯 G-code 또는 표면 경로를 계산합니다. 실행 모드는 `plan_only`이며 워커가 장비를 구동하지 않습니다.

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

저장소 루트의 `site.env`에 메인 담당자가 공유한 브로커 주소와 포트를 입력합니다. 메인 Supervisor의 API 키나 전체 환경 파일은 복사하지 마세요. 운영체제 환경 변수가 파일보다 우선합니다.

```dotenv
KAFKA_BOOTSTRAP_SERVERS=<호스트>:<포트>
```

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
| 슬롯 가공 | `slot_milling` → `slot_plan`. `gcode`, `lifted_gcode`, 슬롯 좌표, 측정값을 포함합니다. |
| 표면 가공 | `surface_path_planning` → `surface_path`. 경로점 `targets[]`과 예상 시간을 포함합니다. |

두 기능은 동일한 A2A 처리기를 사용합니다. 이 프로젝트의 Kafka 전송 방식은 요청의 A2A Message와 응답의 A2A Task를 JSON에 담고 `global_task_id`, `request_id`, `correlation_id`로 대응시킵니다. SKKU PC에 HTTP 포트를 열거나 Supervisor, CAU, UNIST를 설치할 필요가 없습니다.

표면 경로 CSV를 사용할 때만 SKKU PC의 `site.env`에 `SKKU_PATH_FILE=path.csv`를 지정합니다. 상대 경로는 설정 파일 기준이고 내용은 작업 원점 기준 x, y, z(mm)입니다. 슬롯 G-code에는 이 파일을 사용하지 않습니다.

## 연동 확인

메인 대시보드에서 슬롯을 요청한 뒤 통신 기록의 `Supervisor → SKKU`와 `SKKU → Supervisor`가 모두 Kafka인지 확인합니다. 예시 입력은 슬롯 3개, 깊이 1 mm, 공구 지름 6 mm, 회당 절입 0.25 mm입니다. 소프트웨어 검증용 예시로, 장비 운전 조건을 보증하지 않습니다.

워커가 꺼진 동안 들어온 요청은 재생하지 않습니다. 응답이 없으면 브로커, 요청 토픽, 워커 실행 상태를 차례로 확인하고 재요청하세요. 여러 워커를 같은 토픽에 연결하면 요청이 중복 처리될 수 있습니다.

이 프로젝트는 [기존 SKKU 구현](https://github.com/sepengsu/twinverse-integration-demo/tree/b08baaf748229b01d04e922c1432595c54f54f6a/src/skku)을 분리한 저장소입니다. [코드 구성](src/skku/README.md)과 [메인 PC 연동 가이드](https://github.com/sepengsu/twinverse-integration-demo/wiki/SKKU-Integration)를 참고하세요.
