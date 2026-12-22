"""Regression tests ensuring every research topic subject is selectable."""
import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class SubjectCatalogTests(unittest.TestCase):
    def test_all_topic_subjects_are_in_the_dropdown(self):
        topics = json.loads((ROOT / "topics.json").read_text(encoding="utf-8"))
        html = (ROOT / "templates" / "index.html").read_text(encoding="utf-8")
        options = re.findall(
            r'<option\\s+value="([^"]+)"\\s+data-en-name="([^"]+)"',
            html,
        )
        option_names = [name for name, _ in options]
        self.assertEqual(len(topics), 26)
        self.assertEqual(len(option_names), len(set(option_names)))
        self.assertEqual(set(option_names), set(topics))
        self.assertEqual(len(options), 26)
        self.assertTrue(all(english.strip() for _, english in options))

    def test_each_subject_has_exactly_ten_advisory_topics(self):
        topics = json.loads((ROOT / "topics.json").read_text(encoding="utf-8"))
        self.assertEqual(len(topics), 26)
        for subject, entries in topics.items():
            with self.subTest(subject=subject):
                self.assertEqual(len(entries), 10)
                self.assertTrue(all(isinstance(item, str) and item.strip()
                                    for item in entries))


if __name__ == "__main__":
    unittest.main()
