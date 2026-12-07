"""Exact prompt binding must reject ambiguity and inappropriate parent actions."""
import unittest
from screen_prompts_rc5 import prompt_frames


class ExactPromptBindingTests(unittest.TestCase):
    def setUp(self):
        self.prompts = [
            {"prompt": "Log level [Debug]:", "answer": "none", "byte_offset": 10},
            {"prompt": "Setting [Back]:", "answer": "2", "byte_offset": 20},
            {"prompt": "Log level [None]:", "answer": "debug", "byte_offset": 30},
            {"prompt": "Setting [Back]:", "answer": "2", "byte_offset": 40},
            {"prompt": "Log level [Debug]:", "answer": "none", "byte_offset": 50}]

    def test_occurrence_and_parent_resolve_distinct_real_decisions(self):
        selected = prompt_frames(self.prompts, {
            "initial": {"prefix": "Log level", "occurrence": 1},
            "change": {"prefix": "Log level", "answer": "debug", "after": ["Setting", "2"]},
            "stop": {"prefix": "Log level", "answer": "none", "after": ["Setting", "2"]}})
        self.assertEqual([v["byte_offset"] for v in selected.values()], [10, 30, 50])

    def test_ambiguous_missing_wrong_parent_and_invalid_selector_rejected(self):
        for selector in ({"prefix": "Log level"}, {"prefix": "Log level", "occurrence": 4},
                         {"prefix": "Log level", "after": ["Setting", "9"]},
                         {"prefix": "Log level", "occurrence": True}, {"prefix": ""}):
            with self.subTest(selector=selector), self.assertRaises(ValueError):
                prompt_frames(self.prompts, {"test": selector})


if __name__ == "__main__":
    unittest.main()
