"""A01–A32, F40. A traceability edge is a requirement, never a passing gate."""
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[2]


class Lineage(TestCase):
    def test_transitive_coverage_and_negative_mutations(self):
        from tools.check_rc14_lineage import inputs, link
        sources, prior, current = inputs(ROOT)
        joined = list(link(sources, prior, current))
        self.assertEqual(len({row[0] for row in joined}), 623)
        self.assertEqual({row[1] for row in joined}, {"A12-%02d" % i for i in range(1, 35)})
        self.assertEqual({row[2] for row in joined}, {"T13-%02d" % i for i in range(1, 33)})
        self.assertEqual({row[3] for row in joined}, {"A%02d" % i for i in range(1, 33)})
        for changed in (current[:-1], current + [current[0]],
                        [dict(current[0], decision="passed")] + current[1:],
                        [dict(current[0], cases="A99")] + current[1:],
                        [dict(current[0], opposite="")] + current[1:],
                        current[:-1] + [dict(current[-1], cases="A01")]):
            with self.assertRaises(ValueError):
                list(link(sources, prior, changed))
        for old, middle in ((sources[1:], prior), (sources, prior[:-1]),
                            (sources, [dict(prior[0], inherited_families="A12-99")]+prior[1:])):
            with self.assertRaises(ValueError):
                list(link(old, middle, current))

    def test_candidate_register_tracks_the_runtime_without_importing_an_earlier_pass(self):
        import json
        from disktest.version import VERSION
        register = json.loads((ROOT/"docs/0.9.0/rc5/RELEASE-READINESS.json").read_text(encoding="utf-8"))
        self.assertEqual([row["id"] for row in register["gates"]],
                         ["R5-G%d" % number for number in range(1,10)])
        if not register["source"]["sha256"]:
            for gate in register["gates"]:
                self.assertEqual((gate["status"],gate["evidence"]),("open",[]))
        self.assertEqual(register["version"],VERSION)
