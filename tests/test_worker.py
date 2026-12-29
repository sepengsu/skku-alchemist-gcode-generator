import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from skku.app import build_handler
from skku.worker import CAPABILITIES, REQUEST, settings


class WorkerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {}, clear=True))
        self.env = Path(self.enterContext(tempfile.TemporaryDirectory())) / "site.env"

    def test_missing_settings_or_csv_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "KAFKA_BOOTSTRAP_SERVERS"):
            settings(self.env)
        os.environ.update(KAFKA_BOOTSTRAP_SERVERS="broker.invalid:9092", SKKU_PATH_FILE="unknown.csv")
        with self.assertRaisesRegex(ValueError, "SKKU_PATH_FILE"):
            settings(self.env)

    async def test_kafka_worker_advertises_only_the_plan_only_interface(self):
        self.env.write_text("KAFKA_BOOTSTRAP_SERVERS=broker.invalid:9092\nSKKU_PATH_FILE=path.csv\n", encoding="utf8")
        self.env.with_name("path.csv").write_text("0,0,0\n1,1,0\n", encoding="utf8")
        agent, config = settings(self.env)
        self.assertEqual(agent.path_file, self.env.with_name("path.csv").resolve())
        self.assertEqual(config.reply_topic, "a2a.supervisor.reply")
        handler, card, health = build_handler(agent)
        self.addAsyncCleanup(handler.aclose)
        self.assertEqual(card.supported_interfaces[0].url, f"kafka:///{REQUEST}")
        self.assertEqual({skill.id for skill in card.skills}, set(CAPABILITIES))
        self.assertEqual(health()["execution_mode"], "plan_only")
