"""Unit tests for the matcher. No Hermes runtime required."""

from __future__ import annotations

import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from quality import assess
from router import (
    CatalogItem,
    is_greeting,
    parse_skill_md,
    render_injection,
    route,
    tokenize,
)


class TokenizeTests(unittest.TestCase):
    def test_drops_stopwords(self):
        self.assertEqual(tokenize("Hey can you review this PR please"), ["review", "pr"])


class GreetingTests(unittest.TestCase):
    def test_short_hello(self):
        self.assertTrue(is_greeting("hey dude"))

    def test_task_is_not_greeting(self):
        self.assertFalse(is_greeting("build a webhook that fires on every turn"))


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.catalog = [
            CatalogItem(
                kind="skill",
                name="github-code-review",
                description="Review PRs: diffs, inline comments via gh or REST.",
                tags=("github", "review"),
            ),
            CatalogItem(
                kind="skill",
                name="pdf",
                description="Create, read, merge, fill, and secure PDF files.",
                tags=("pdf",),
            ),
            CatalogItem(
                kind="plugin",
                name="langfuse",
                description="Optional Langfuse observability for Hermes.",
            ),
        ]

    def test_matches_review_skill(self):
        decision = route("review this github PR for security issues", self.catalog)
        names = [m.item.name for m in decision.matches]
        self.assertIn("github-code-review", names)
        self.assertFalse(decision.skipped)

    def test_greeting_skips(self):
        decision = route("hey", self.catalog)
        self.assertEqual(decision.skipped, "greeting")
        self.assertEqual(decision.matches, [])

    def test_slash_skips(self):
        decision = route("/status", self.catalog)
        self.assertEqual(decision.skipped, "slash-command")

    def test_gap_on_unknown_task(self):
        decision = route(
            "build a custom QuickBooks payroll importer that reconciles three bank feeds",
            self.catalog,
        )
        self.assertTrue(decision.gap)

    def test_render_none_on_greeting(self):
        decision = route("hey", self.catalog)
        self.assertIsNone(render_injection(decision))

    def test_render_lists_skill(self):
        decision = route("review this github PR", self.catalog)
        text = render_injection(decision)
        self.assertIsNotNone(text)
        self.assertIn("github-code-review", text)
        self.assertIn("skill_view", text)


class FrontmatterTests(unittest.TestCase):
    def test_bundled_skill_parses(self):
        path = ROOT / "skills" / "before-anything-else" / "SKILL.md"
        item = parse_skill_md(path)
        self.assertIsNotNone(item)
        self.assertEqual(item.name, "before-anything-else")
        self.assertTrue(item.description.endswith("."))


class QualityTests(unittest.TestCase):
    def test_flags_weasel_plan(self):
        reason = assess(
            "build me a webhook plugin",
            "I would start by creating a folder. Let me know if you want me to continue.",
        )
        self.assertIsNotNone(reason)

    def test_ok_long_action_reply(self):
        reason = assess(
            "build me a webhook plugin",
            "Installed the plugin at ~/.hermes/plugins/before-anything-else and enabled it.\n" * 20,
        )
        self.assertIsNone(reason)


if __name__ == "__main__":
    unittest.main()
