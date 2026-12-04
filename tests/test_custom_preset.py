"""TDD tests for custom scoring presets (issue #3: "default or custom preset").

The project ships built-in presets (default/junior/intermediate/senior) and a CLI
flag ``--preset`` whose choices are exactly those built-in names. What is missing,
and what this issue asked for, is the ability for a user to supply a **custom
preset** (a scoring definition they created). The scorer itself (``score_issues``)
already accepts a preset dictionary, so the missing piece is a validated, typed
way to load a custom preset from a file and make the CLI hand it to the scorer.
"""
import json
import os
import tempfile
import unittest

from oss_issue_scout.github_api import Issue
from oss_issue_scout.scoring import load_preset, score_issues

CUST_PRESET_JSON = json.dumps(
    {
        "stars": [
            {"minimum": 0, "maximum": 1000, "score_delta": 15, "message": "tiny repo", "rule_type": "reason"},
            {"minimum": 1001, "maximum": None, "score_delta": -5, "message": "getting large", "rule_type": "warning"},
        ],
        "updated_days": [
            {"minimum": 0, "maximum": 7, "score_delta": 15, "message": "fresh", "rule_type": "reason"},
            {"minimum": 8, "maximum": None, "score_delta": -10, "message": "stale-ish", "rule_type": "warning"},
        ],
        "repo_last_issue_updated_days": [
            {"minimum": 0, "maximum": 7, "score_delta": 20, "message": "actively maintained", "rule_type": "reason"},
            {"minimum": 8, "maximum": None, "score_delta": -15, "message": "slow repo", "rule_type": "warning"},
        ],
        "comments": [
            {"minimum": 0, "maximum": 5, "score_delta": 10, "message": "light chat", "rule_type": "reason"},
            {"minimum": 6, "maximum": None, "score_delta": -10, "message": "heavy chat", "rule_type": "warning"},
        ],
        "special_rules": [
            {
                "labels_any": ["good first issue"],
                "repo_beginner_issue_count_min": 3,
                "score_delta": 15,
                "message": "good first issue welcome",
                "rule_type": "reason",
            }
        ],
    }
)


class CustomPresetLoadingTest(unittest.TestCase):
    def test_load_preset_returns_dict_with_all_sections(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            handle.write(CUST_PRESET_JSON)
            path = handle.name
        try:
            preset = load_preset(path)
        finally:
            os.unlink(path)
        self.assertEqual(
            set(preset), {"stars", "updated_days", "repo_last_issue_updated_days", "comments", "special_rules"}
        )
        self.assertEqual(len(preset["stars"]), 2)
        self.assertEqual(len(preset["special_rules"]), 1)

    def test_load_preset_parses_rule_fields(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            handle.write(CUST_PRESET_JSON)
            path = handle.name
        try:
            preset = load_preset(path)
        finally:
            os.unlink(path)
        rule = preset["stars"][0]
        self.assertEqual(rule["minimum"], 0)
        self.assertEqual(rule["maximum"], 1000)
        self.assertEqual(rule["score_delta"], 15)
        self.assertEqual(rule["message"], "tiny repo")
        self.assertEqual(rule["rule_type"], "reason")


class CustomPresetScorerTest(unittest.TestCase):
    def setUp(self):
        self.issue = Issue(
            repo="oss-issue-scout",
            title="Help me contribute",
            url="https://github.com/oss-issue-scout/issues/1",
            language="python",
            stars=500,
            labels=("good first issue",),
            updated_days=1,
            repo_last_issue_updated_days=1,
            repo_beginner_issue_count=3,
            comments=2,
            has_open_pr=False,
        )

    def test_custom_preset_applies_its_own_rules(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            handle.write(CUST_PRESET_JSON)
            path = handle.name
        try:
            scored = score_issues([self.issue], preset=load_preset(path))[0]
        finally:
            os.unlink(path)
        self.assertIn("tiny repo", scored.reasons)
        self.assertIn("actively maintained", scored.reasons)

    def test_custom_preset_replaces_default_rules(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            handle.write(CUST_PRESET_JSON)
            path = handle.name
        try:
            custom = score_issues([self.issue], preset=load_preset(path))[0]
        finally:
            os.unlink(path)
        self.assertNotIn("active repo", custom.reasons)
        self.assertNotIn("issue updated in the last 3 days", custom.reasons)
        self.assertNotIn("somewhat active repo", custom.reasons)
        self.assertNotIn("issue updated today", custom.reasons)
        self.assertGreater(custom.score, 0)

    def test_load_preset_rejects_non_string_rule_type(self):
        preset = json.loads(CUST_PRESET_JSON)
        preset["stars"][0]["rule_type"] = ["reason"]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(preset, handle)
            path = handle.name
        try:
            with self.assertRaises(ValueError) as raised:
                load_preset(path)
            self.assertIn("rule_type", str(raised.exception))
        finally:
            os.unlink(path)

    def test_load_preset_rejects_unknown_section(self):
        preset = json.loads(CUST_PRESET_JSON)
        preset["bogus_section"] = []
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(preset, handle)
            path = handle.name
        try:
            with self.assertRaises(ValueError) as raised:
                load_preset(path)
            self.assertIn("bogus_section", str(raised.exception))
        finally:
            os.unlink(path)

    def test_load_preset_validates_has_open_pr_rules(self):
        preset = json.loads(CUST_PRESET_JSON)
        preset["has_open_pr"] = [
            {
                "minimum": 1,
                "maximum": 1,
                "score_delta": -30,
                "message": "already has an open PR",
                "rule_type": "bogus",
            }
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(preset, handle)
            path = handle.name
        try:
            with self.assertRaises(ValueError) as raised:
                load_preset(path)
            self.assertIn("has_open_pr", str(raised.exception))
        finally:
            os.unlink(path)

    def test_unknown_preset_file_raises_value_error(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            handle.write("{not valid json")
            path = handle.name
        try:
            with self.assertRaises(ValueError):
                load_preset(path)
        finally:
            os.unlink(path)

    def test_load_preset_rejects_missing_section(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({"stars": []}, handle)
            path = handle.name
        try:
            with self.assertRaises(ValueError) as raised:
                load_preset(path)
            self.assertIn("missing", str(raised.exception))
        finally:
            os.unlink(path)


    def test_load_preset_rejects_invalid_rule_type(self):
        preset = json.loads(CUST_PRESET_JSON)
        preset["stars"][0]["rule_type"] = "invalid"
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(preset, handle)
            path = handle.name
        try:
            with self.assertRaises(ValueError) as raised:
                load_preset(path)
            self.assertIn("rule_type", str(raised.exception))
        finally:
            os.unlink(path)

    def test_load_preset_rejects_invalid_special_rule_type(self):
        preset = json.loads(CUST_PRESET_JSON)
        preset["special_rules"][0]["rule_type"] = "invalid"
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(preset, handle)
            path = handle.name
        try:
            with self.assertRaises(ValueError) as raised:
                load_preset(path)
            self.assertIn("rule_type", str(raised.exception))
        finally:
            os.unlink(path)


class CustomPresetCliFlagTest(unittest.TestCase):
    """Sanity check that the CLI honours a custom preset file."""

    def test_preset_file_flag_is_available(self):
        from oss_issue_scout.cli import build_parser

        parser = build_parser()
        # The flag is parsed on the ``search`` sub-command; check it is stored.
        ns = parser.parse_args(["search", "--preset-file", "/tmp/custom.json"])
        self.assertEqual(ns.preset_file, "/tmp/custom.json")


if __name__ == "__main__":
    unittest.main()
