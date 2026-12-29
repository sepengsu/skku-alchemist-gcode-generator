# SKKU Agent 내부 구성

[설치 및 실행 방법](../../README.md) · [통합 프로젝트](https://github.com/sepengsu/twinverse-integration-demo/tree/jaewon-integration)

| 파일 | 역할 |
| --- | --- |
| [worker.py](worker.py) | 독립 Kafka 워커를 시작하고 환경 설정을 읽습니다. |
| [contracts.py](contracts.py) · [models.py](models.py) | Supervisor와 공유하는 입력·결과 모델입니다. |
| [app.py](app.py) · [executor.py](executor.py) | 요청 종류에 따라 A2A 작업을 처리하고 결과를 반환합니다. |
| [designer.py](designer.py) | LLM이 Supervisor의 부탁을 읽고 홈의 배치를 정한 뒤 결과를 자기 말로 답합니다. |
| [slots.py](slots.py) · [measure.py](measure.py) | 슬롯 배치와 G-code를 만들고 생성된 경로를 다시 측정합니다. |
| [reach.py](reach.py) | 시편과 로봇팔 도달 범위를 계산합니다. |
| [surface_path.py](surface_path.py) · [gcode.py](gcode.py) | 표면 경로점과 교차 가공 경로를 계산합니다. |
| [runtime](runtime/) | Kafka 메시지, 송수신, A2A 통신과 모델 호출을 처리합니다. |

Kafka 워커는 슬롯 가공과 표면 경로 계산을 제공합니다. 로컬 HTTP 개발 모드는 통합 프로젝트가 실행합니다. 이 모드에서 Twinverse MCP를 연결하면 기존 로봇 상태 조회, 경로 계획, 요청 검증 기능을 사용할 수 있습니다.
