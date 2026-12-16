"""Regression coverage for the local, reversible preference memory."""
from __future__ import annotations

import sys
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / ".agents/skills/office-agent/scripts"
sys.path.insert(0, str(SCRIPTS))

import memory_manager


class MemoryManagerTests(unittest.TestCase):
    def test_legacy_markdown_is_imported_once_as_low_confidence_events(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "workspace"
            memory_root = root / "memory"
            memory_root.mkdir(parents=True)
            (memory_root / "profile.md").write_text("# 用户偏好画像\n- palette_id: sage\n", encoding="utf-8")
            (memory_root / "feedback.md").write_text("## 历史\n- 用户反馈: 图表太密\n- 提炼规则: 单页图表数 <= 2\n", encoding="utf-8")
            memory_manager.init_store(root)
            events = memory_manager.load_events(root)
            self.assertEqual(len(events), 2)
            self.assertTrue(all(event["source"] == "imported" for event in events))
            memory_manager.init_store(root)
            self.assertEqual(len(memory_manager.load_events(root)), 2)

    def test_unified_cli_routes_memory_lifecycle(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "workspace"
            cli = ROOT / ".agents/skills/office-agent/scripts/office_agent.py"
            subprocess.run([sys.executable, str(cli), "memory", "init", str(root)], check=True, capture_output=True, text=True)
            record_result = subprocess.run([
                sys.executable, str(cli), "memory", "record", str(root),
                "--kind", "preference", "--key", "palette_id", "--value", "teal",
                "--polarity", "prefer", "--artifact-type", "pptx", "--scenario", "software",
            ], check=True, capture_output=True, text=True)
            event_id = json.loads(record_result.stdout)["id"]
            result = subprocess.run([
                sys.executable, str(cli), "memory", "context", str(root),
                "--artifact-type", "pptx", "--scenario", "software",
            ], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(result.stdout)["preferences"][0]["value"], "teal")
            subprocess.run([sys.executable, str(cli), "memory", "retract", str(root), event_id], check=True, capture_output=True, text=True)
            result = subprocess.run([
                sys.executable, str(cli), "memory", "context", str(root),
                "--artifact-type", "pptx", "--scenario", "software",
            ], check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(result.stdout)["preferences"], [])

    def test_context_prefers_specific_recent_explicit_event(self):
        with tempfile.TemporaryDirectory() as temp:
            memory_manager.record(
                temp,
                kind="preference",
                key="palette_id",
                value="sage",
                polarity="prefer",
                source="inferred",
                confidence=0.55,
                scope={"scenario": "software"},
                created_at="2025-01-01T00:00:00Z",
            )
            memory_manager.record(
                temp,
                kind="preference",
                key="palette_id",
                value="teal",
                polarity="prefer",
                source="explicit",
                confidence=1.0,
                scope={"scenario": "software", "artifact_type": "pptx"},
                created_at="2026-10-01T00:00:00Z",
            )
            result = memory_manager.context(
                temp,
                scenario="software",
                artifact_type="pptx",
                now="2026-11-01T00:00:00Z",
            )
            self.assertEqual(result["preferences"][0]["value"], "teal")
            self.assertEqual(result["scope"]["scenario"], "software")

    def test_retract_keeps_event_log_but_removes_event_from_context(self):
        with tempfile.TemporaryDirectory() as temp:
            event = memory_manager.record(
                temp, kind="feedback", key="layout_density", value="sparse", polarity="prefer"
            )
            memory_manager.record(temp, kind="retract", target_event_id=event["id"])
            self.assertEqual(len(memory_manager.load_events(temp)), 2)
            self.assertEqual(memory_manager.context(temp)["preferences"], [])

    def test_materialize_writes_machine_and_human_readable_indexes(self):
        with tempfile.TemporaryDirectory() as temp:
            memory_manager.record(
                temp,
                kind="preference",
                key="palette_id",
                value="teal",
                polarity="prefer",
                scope={"scenario": "software"},
            )
            memory_manager.record(
                temp,
                kind="delivery",
                key="deck-1",
                value={"name": "demo", "scenario": "software"},
                artifact="decks/demo",
            )
            memory_manager.materialize(temp, scenario="software")
            root = Path(temp) / "memory"
            self.assertIn("palette_id", (root / "profile.md").read_text(encoding="utf-8"))
            self.assertIn("demo", (root / "decks.md").read_text(encoding="utf-8"))
            self.assertTrue((root / "profile.json").is_file())
            self.assertTrue((root / "template-index.json").is_file())


if __name__ == "__main__":
    unittest.main()
