"""Synthetic unit fixtures test the protocol; they are never real benchmark evidence."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from benchmark import CRITERIA, aggregate, prepare, read_json, write_json


class BenchmarkProtocolTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "request.md").write_text("Make a customer solution from the attached official source.\n")
        (self.root / "source.md").write_text("A frozen public source snapshot.\n")
        for tool in ("office_agent", "ppt_master"):
            with ZipFile(self.root / (tool + ".pptx"), "w") as package:
                package.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
                package.writestr("ppt/presentation.xml", '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:sldIdLst><p:sldId id="256"/></p:sldIdLst></p:presentation>')
                package.writestr("ppt/slides/slide1.xml", '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"><p:text>Customer task</p:text></p:sld>')
                package.writestr("docProps/core.xml", f'<Properties><creator>{tool}</creator><created>2026-10-27</created></Properties>')
                package.writestr("docProps/app.xml", f'<Properties><Application>{tool}</Application></Properties>')
                package.comment = (tool + " provenance").encode()
        run = {"tool_version": "fixture-1", "model": "synthetic-test-only", "model_settings": {"temperature": 0},
               "system_prompt_or_skill_reference": "unit-test fixture", "asset_permissions": "test fixture only",
               "manual_interventions": [], "human_editing_minutes": 0, "elapsed_seconds": 10,
               "prompt_file": "request.md"}
        self.config = {"protocol_version": 1, "conditions": {"page_budget": 10, "time_limit_seconds": 60,
                       "human_editing_minutes_limit": 0, "network_policy": "none", "asset_policy": "fixture only",
                       "player_environment": "synthetic unit test", "font_environment": "not rendered"},
                       "scenarios": [{"id": f"scenario-{i}", "request": "request.md", "materials": ["source.md"],
                         "candidates": {name: {"status": "complete", "pptx": name + ".pptx", "run": copy.deepcopy(run)}
                                        for name in ("office_agent", "ppt_master")}} for i in range(3)]}

    def prepare(self, name="comparison"):
        write_json(self.root / "config.json", self.config)
        output = self.root / name
        result = prepare(self.root / "config.json", output)
        return output, result

    def review(self, output, reviewer_id, preferences, *, kind="human", independent=True):
        mapping = read_json(output / "organizer/mapping.json")
        review = read_json(output / "review/review-template.json")
        review.update(status="submitted", reviewer={"id": reviewer_id, "kind": kind, "independence_attested": independent})
        for entry, task, preference in zip(review["tasks"], mapping["tasks"], preferences):
            if preference is None:
                continue
            label = "tie" if preference == "tie" else next(k for k, v in task["labels"].items() if v["candidate"] == preference)
            entry.update(status="completed", preference=label,
                         scores={label: {c: 4 for c in CRITERIA} for label in ("A", "B")},
                         comment="Synthetic fixture to test aggregation, not a real review.")
        path = output / (reviewer_id.strip().replace("/", "_") + ".json")
        write_json(path, review)
        return path

    def test_missing_baseline_is_pending_and_no_one_sided_deck_is_sent(self):
        for s in self.config["scenarios"]:
            s["candidates"]["ppt_master"].update(status="pending", pptx=None, run={})
        output, result = self.prepare()
        self.assertEqual((result["ready_tasks"], result["pending_tasks"]), (0, 3))
        self.assertEqual(list((output / "review").rglob("*.pptx")), [])
        report = aggregate(output / "organizer/mapping.json", [])
        self.assertEqual(report["status"], "pending")
        self.assertFalse(report["formal_comparison_complete"])
        self.assertEqual(report["office_agent_majority_wins"], 0)

    def test_prepare_separates_map_strips_provenance_and_preserves_original(self):
        original = (self.root / "office_agent.pptx").read_bytes()
        with patch("benchmark.random.SystemRandom.shuffle", lambda _self, values: values.reverse()):
            output, result = self.prepare()
        self.assertEqual(result["ready_tasks"], 3)
        mapping = read_json(output / "organizer/mapping.json")
        self.assertEqual(mapping["tasks"][0]["labels"]["A"]["candidate"], "ppt_master")
        self.assertEqual((self.root / "office_agent.pptx").read_bytes(), original)
        self.assertFalse((output / "review/mapping.json").exists())
        public = json.dumps(read_json(output / "review/tasks.json"))
        self.assertNotIn("office_agent", public)
        self.assertNotIn("ppt_master", public)
        self.assertEqual((output / "review/task-01/request.md").read_bytes(), (self.root / "request.md").read_bytes())
        with ZipFile(output / "review/task-01/A.pptx") as deck:
            self.assertEqual(deck.comment, b"")
            self.assertEqual(len(ET.fromstring(deck.read("docProps/core.xml"))), 0)
            self.assertEqual(len(ET.fromstring(deck.read("docProps/app.xml"))), 0)

    def test_visible_identity_is_rejected_without_changing_source(self):
        with ZipFile(self.root / "office_agent.pptx", "a") as deck:
            deck.writestr("ppt/notesSlides/notesSlide1.xml", "<notes>Office-Agent created this</notes>")
        with self.assertRaisesRegex(ValueError, "identity is visible"):
            self.prepare()
        self.assertFalse((self.root / "comparison").exists())
        self.assertEqual(list(self.root.glob("comparison.tmp-*")), [])

    def test_common_materials_cannot_reveal_a_candidate_identity(self):
        (self.root / "source.md").write_text("Source packet authored by Office-Agent contributors.")
        with self.assertRaisesRegex(ValueError, "identity is visible in common material"):
            self.prepare()
        self.assertEqual((self.root / "source.md").read_text(), "Source packet authored by Office-Agent contributors.")

    def test_completed_runs_need_metadata_and_the_same_prompt(self):
        for key in ("model", "asset_permissions", "manual_interventions"):
            with self.subTest(key=key):
                original = copy.deepcopy(self.config)
                del self.config["scenarios"][0]["candidates"]["office_agent"]["run"][key]
                with self.assertRaises(ValueError):
                    self.prepare()
                self.config = original
        (self.root / "other.md").write_text("A different task")
        self.config["scenarios"][0]["candidates"]["office_agent"]["run"]["prompt_file"] = "other.md"
        with self.assertRaisesRegex(ValueError, "differs from the common task"):
            self.prepare()

    def test_common_budget_is_enforced(self):
        for field, value in (("time_limit_seconds", 5), ("page_budget", 0), ("network_policy", None)):
            original = copy.deepcopy(self.config)
            self.config["conditions"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.prepare()
            self.config = original

    def test_three_independent_humans_and_two_majorities_meet_the_gate(self):
        output, _ = self.prepare()
        ours, baseline = "office_agent", "ppt_master"
        reviews = [self.review(output, "human-1", [ours, ours, baseline]),
                   self.review(output, "human-2", [ours, ours, baseline]),
                   self.review(output, "human-3", [baseline, baseline, ours])]
        report = aggregate(output / "organizer/mapping.json", reviews)
        self.assertEqual(report["status"], "met")
        self.assertEqual(report["independent_humans_counted"], 3)
        self.assertEqual(report["independent_humans_completed_all_tasks"], 3)
        self.assertEqual(report["office_agent_majority_wins"], 2)
        self.assertEqual(report["scenarios"][0]["mean_scores"][ours]["accuracy"], 4)

    def test_ties_count_in_the_denominator_and_are_not_wins(self):
        output, _ = self.prepare()
        reviews = [self.review(output, "human-1", ["office_agent"] * 3),
                   self.review(output, "human-2", ["tie"] * 3),
                   self.review(output, "human-3", ["tie"] * 3)]
        report = aggregate(output / "organizer/mapping.json", reviews)
        self.assertEqual(report["status"], "not_met")
        self.assertEqual(report["office_agent_majority_wins"], 0)

    def test_two_scenarios_cannot_satisfy_the_three_scenario_gate(self):
        self.config["scenarios"] = self.config["scenarios"][:2]
        output, _ = self.prepare()
        reviews = [self.review(output, f"human-{i}", ["office_agent"] * 2) for i in range(3)]
        report = aggregate(output / "organizer/mapping.json", reviews)
        self.assertEqual(report["status"], "pending")
        self.assertEqual(report["office_agent_majority_wins"], 2)
        self.assertFalse(report["formal_comparison_complete"])

    def test_nine_people_reviewing_one_task_each_do_not_replace_three_complete_reviewers(self):
        output, _ = self.prepare()
        reviews = []
        for task in range(3):
            preferences = [None, None, None]
            preferences[task] = "office_agent"
            for person in range(3):
                reviews.append(self.review(output, f"human-{task}-{person}", preferences))
        report = aggregate(output / "organizer/mapping.json", reviews)
        self.assertEqual(report["status"], "pending")
        self.assertEqual(report["independent_humans_counted"], 9)
        self.assertEqual(report["independent_humans_completed_all_tasks"], 0)
        self.assertFalse(report["formal_comparison_complete"])

    def test_missing_or_unfinished_tasks_cannot_complete_a_comparison(self):
        output, _ = self.prepare()
        reviews = [self.review(output, "human-1", ["office_agent"] * 3),
                   self.review(output, "human-2", ["office_agent"] * 3),
                   self.review(output, "human-3", ["office_agent", None, None])]
        partial = read_json(reviews[-1])
        partial["tasks"][1]["preference"] = "A"  # unfinished stray values still do not count
        partial["tasks"].pop()
        write_json(reviews[-1], partial)
        report = aggregate(output / "organizer/mapping.json", reviews)
        self.assertEqual(report["status"], "pending")
        self.assertEqual([r["status"] for r in report["scenarios"]], ["complete", "pending", "pending"])
        self.assertEqual(report["office_agent_majority_wins"], 1)

    def test_duplicate_reviewer_ids_are_rejected_case_insensitively(self):
        output, _ = self.prepare()
        first = self.review(output, "human-1", ["office_agent"] * 3)
        second = self.review(output, " HUMAN-1 ", ["office_agent"] * 3)
        with self.assertRaisesRegex(ValueError, "duplicate reviewer"):
            aggregate(output / "organizer/mapping.json", [first, second])

    def test_models_and_involved_humans_are_auxiliary_only(self):
        output, _ = self.prepare()
        reviews = [self.review(output, "model-1", ["office_agent"] * 3, kind="model"),
                   self.review(output, "model-2", ["office_agent"] * 3, kind="model"),
                   self.review(output, "involved-human", ["office_agent"] * 3, independent=False)]
        report = aggregate(output / "organizer/mapping.json", reviews)
        self.assertEqual(report["status"], "pending")
        self.assertEqual(report["independent_humans_counted"], 0)
        self.assertEqual(len(report["auxiliary_reviews_not_counted"]), 3)

    def test_bad_scores_unknown_duplicate_tasks_and_wrong_bundle_are_rejected(self):
        output, _ = self.prepare()
        path = self.review(output, "human-1", ["office_agent"] * 3)
        original = read_json(path)
        variants = []
        wrong = copy.deepcopy(original); wrong["bundle_id"] = "other"; variants.append(wrong)
        wrong = copy.deepcopy(original); wrong["tasks"][0]["scores"]["A"]["accuracy"] = True; variants.append(wrong)
        wrong = copy.deepcopy(original); wrong["tasks"][0]["scores"]["A"]["accuracy"] = 6; variants.append(wrong)
        wrong = copy.deepcopy(original); wrong["tasks"].append(wrong["tasks"][0]); variants.append(wrong)
        wrong = copy.deepcopy(original); wrong["tasks"][0]["task_id"] = "unknown"; variants.append(wrong)
        for i, wrong in enumerate(variants):
            write_json(path, wrong)
            with self.subTest(case=i), self.assertRaises(ValueError):
                aggregate(output / "organizer/mapping.json", [path])

    def test_reviewing_a_missing_baseline_and_overwriting_a_bundle_are_rejected(self):
        for scenario in self.config["scenarios"]:
            scenario["candidates"]["ppt_master"].update(status="pending")
        output, _ = self.prepare()
        review = read_json(output / "review/review-template.json")
        review.update(status="submitted", reviewer={"id": "human-1", "kind": "human", "independence_attested": True})
        review["tasks"][0]["status"] = "completed"
        path = output / "bad-review.json"; write_json(path, review)
        with self.assertRaisesRegex(ValueError, "missing comparison inputs"):
            aggregate(output / "organizer/mapping.json", [path])
        with self.assertRaisesRegex(ValueError, "output already exists"):
            self.prepare()


if __name__ == "__main__":
    unittest.main()
