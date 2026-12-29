"""A2A endpoint and Kafka settings used by the standalone SKKU process."""
from pathlib import Path
from typing import Any, Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, PositiveFloat, SecretStr, model_validator


class A2AEndpointConfig(BaseModel):
    """Connection information for an A2A agent endpoint."""

    model_config = ConfigDict(extra="forbid")

    host: str = "127.0.0.1"
    port: int = Field(default=9000, ge=1, le=65535)
    base_url: AnyHttpUrl | None = None
    path_prefix: str = ""
    timeout_seconds: PositiveFloat = 60.0
    retries: int = Field(default=2, ge=0)
    streaming: bool = False
    # 값을 넣으면 요청을 먼저 접수시키고 이 간격으로 상태를 물어봅니다. 승인을 기다리는 긴 작업에 씁니다.
    poll_interval_seconds: PositiveFloat | None = None

    @model_validator(mode="after")
    def normalize_path_prefix(self) -> "A2AEndpointConfig":
        if self.path_prefix and not self.path_prefix.startswith("/"):
            self.path_prefix = f"/{self.path_prefix}"
        if self.path_prefix == "/":
            self.path_prefix = ""
        return self

    def base_url_string(self) -> str:
        if self.base_url is not None:
            return str(self.base_url).rstrip("/")
        return f"http://{self.host}:{self.port}"

    def interface_url(self) -> str:
        return f"{self.base_url_string()}{self.path_prefix}"


class BackendConfig(BaseModel):
    """Backend adapter selection for an agent."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["mcp", "rest", "mqtt", "a2a", "llm", "unity"] = "a2a"


class McpEndpointConfig(BaseModel):
    """Connection information for an MCP server used by an agent."""

    model_config = ConfigDict(extra="forbid")

    transport: Literal["streamable-http", "sse", "stdio", "kafka"] = "streamable-http"
    url: AnyHttpUrl | None = None
    timeout_seconds: PositiveFloat = 60.0

    @model_validator(mode="after")
    def require_url_for_network_transport(self) -> "McpEndpointConfig":
        if self.transport in {"streamable-http", "sse"} and self.url is None:
            raise ValueError(f"MCP URL is required for {self.transport} transport")
        return self


class AgentConfig(BaseModel):
    """A2A agent and its optional downstream MCP endpoint."""

    model_config = ConfigDict(extra="forbid")

    name: str
    enabled: bool = True
    mode: Literal["remote"] = "remote"
    description: str = ""
    capabilities: list[str] = Field(default_factory=list)
    a2a: A2AEndpointConfig
    backend: BackendConfig = Field(default_factory=BackendConfig)
    mcp: McpEndpointConfig | None = None
    # 성균관대 경로를 직접 만들지 않고 파일(x,y,z mm)에서 읽을 때만 적습니다.
    path_file: Path | None = None
    # http: 주소로 바로 부름, kafka: 다른 PC에 있어 AWS 서버를 거쳐 부름
    transport: Literal["http", "kafka"] = "http"
    kafka_request_topic: str = ""

    def request_topic(self, agent_id: str) -> str:
        return self.kafka_request_topic or f"a2a.{agent_id}.request"


class LlmConfig(BaseModel):
    """부탁을 읽고 배치를 정하는 모델. 키가 없으면 LLM 없이 계산만 합니다."""

    model_config = ConfigDict(extra="forbid")

    model: str = "openrouter:anthropic/claude-sonnet-5.6"  # 제공자:모델명
    key: SecretStr = SecretStr("")
    url: str = ""
    options: dict[str, Any] = Field(default_factory=lambda: {"reasoning_effort": "low"})


class KafkaTransportConfig(BaseModel):
    """다른 PC의 기관을 부를 때 거치는 AWS 서버(Kafka)."""

    model_config = ConfigDict(extra="forbid")

    bootstrap_servers: str = ""
    reply_topic: str = "a2a.supervisor.reply"
    first_reply_timeout_seconds: PositiveFloat = 20.0
    # 기관은 일하는 동안에도 10초마다 답합니다. 이 시간 동안 소식이 없으면 끊긴 것으로 봅니다.
    idle_reply_timeout_seconds: PositiveFloat = 25.0

    def client_options(self) -> dict[str, Any]:
        if not self.bootstrap_servers.strip():
            raise ValueError("서버 주소가 없습니다. site.env의 KAFKA_BOOTSTRAP_SERVERS에 적으세요.")
        return {"bootstrap_servers": self.bootstrap_servers.strip(), "request_timeout_ms": 15_000}
