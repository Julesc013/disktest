"""Maintained prose formatting; never rewrite archived release evidence."""
import unittest

from tools.check_public_markdown import normalize


class PublicMarkdownTests(unittest.TestCase):
    def test_prose_unwrap_preserves_structure_and_deliberate_breaks(self):
        previous = ("# Heading\n\nA natural prose\nparagraph.\n\n- A list\n  item.\n- Next item.\n\n"
                    "| One | Two |\n| --- | --- |\n| A | B |\n\n```sh\n"
                    "echo line-one\necho line-two\n```\n\nExplicit break  \nkept here.\n")
        expected = previous.replace("prose\nparagraph", "prose paragraph").replace("list\n  item", "list item")
        self.assertEqual(normalize(previous), expected)
        self.assertEqual(normalize(expected), expected)
