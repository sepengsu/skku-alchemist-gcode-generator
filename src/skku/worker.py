"""Run the independent, plan-only SKKU A2A worker without an HTTP listener."""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
from pathlib import Path

from dotenv import dotenv_values

from skku.app import build_handler
from skku.runtime.config import AgentConfig, KafkaTransportConfig
from skku.runtime.kafka_worker import KafkaAgentWorker


AGENT = "skku_robot"
REQUEST = "a2a.skku_path.request"
CAPABILITIES = ("slot_milling", "surface_path_planning")


def settings(env_file: Path) -> tuple[AgentConfig, KafkaTransportConfig]:
    env = {**dotenv_values(env_file), **os.environ}
    kafka = KafkaTransportConfig(bootstrap_servers=(env.get("KAFKA_BOOTSTRAP_SERVERS") or "").strip())
    kafka.client_options()
    path = (env.get("SKKU_PATH_FILE") or "").strip()
    path_file = (env_file.resolve().parent / path).resolve() if path else None
    if path_file and not path_file.is_file():
        raise ValueError("Check SKKU_PATH_FILE in the worker's site.env.")
    agent = AgentConfig(
        name="skku-path-agent", description="성균관대 가공 경로 Agent", capabilities=list(CAPABILITIES),
        transport="kafka", kafka_request_topic=REQUEST, path_file=path_file, a2a={"port": 9001},
    )
    return agent, kafka


async def serve(agent: AgentConfig, kafka: KafkaTransportConfig) -> None:
    handler, card, health = build_handler(agent)
    worker = KafkaAgentWorker(AGENT, agent.request_topic(AGENT), kafka, handler, card, health)
    try:
        await worker.link.start()
        print(f"SKKU plan_only | {worker.link.topic} -> {kafka.reply_topic}", flush=True)
        await asyncio.Event().wait()
    finally:
        await worker.close()
        await handler.aclose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=Path("site.env"))
    parser.add_argument("--check", action="store_true", help="Validate configuration without contacting Kafka.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    try:
        agent, kafka = settings(args.env_file)
        if args.check:
            print(f"SKKU configuration OK | {REQUEST} -> {kafka.reply_topic} | {', '.join(CAPABILITIES)}")
            return
        asyncio.run(serve(agent, kafka))
    except KeyboardInterrupt:
        pass
    except ValueError as exc:
        raise SystemExit(str(exc)) from None


if __name__ == "__main__":
    main()
