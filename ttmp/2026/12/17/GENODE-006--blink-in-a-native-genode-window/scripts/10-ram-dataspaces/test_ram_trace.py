#!/usr/bin/env python3
"""Run with python3 -B test_ram_trace.py."""
import unittest
from ram_trace import parse, POOL

TRACE = [
    "RDS browser 1 open 0\r\r\n",
    f"RDS browser 2 alloc {POOL}",
    "RDS panel 1 open 0",
    "RDS browser 3 alloc 4096",
    "RDS panel 2 alloc 4096",
    "[init -> runtime -> browser] RDS browser 4 alloc 4096",
    "[init -> runtime -> leitzentrale -> manager] duo browser bytes=536883200 caps=83",
    "end sample",
    f"RDS browser 4 free {POOL}",
    "RDS browser 5 free 4096",
    "RDS browser 6 close 0",
    "RDS browser 1 open 0",
    "RDS browser 2 alloc 8192",
]


class RamTraceTest(unittest.TestCase):
    def test_snapshot_is_per_subject_and_ignores_prefixed_messages(self):
        browser, panel = parse(TRACE, through="end sample")
        self.assertEqual([browser["live_bytes"], panel["live_bytes"]], [POOL + 4096, 4096])
        self.assertEqual(browser["other_live_bytes"], 4096)
        self.assertEqual(browser["live_512_mib_bytes"], POOL)
        self.assertEqual(browser["sizes"][0]["first"], 2)
        self.assertEqual(browser["latest_report"]["difference"], 8192)
        self.assertEqual(browser["latest_report"]["line"], 7)
        self.assertEqual(parse(TRACE, at_line=7), [browser, panel])

    def test_close_and_reopen(self):
        first, panel, second = parse(TRACE)
        self.assertEqual([first["live_bytes"], first["end"], first["peak_bytes"]], [0, 11, POOL + 4096])
        self.assertEqual(first["sizes"][0]["freed"], 1)
        self.assertEqual([second["generation"], second["live_bytes"]], [2, 8192])
        self.assertIsNone(second["latest_report"])
        self.assertEqual(panel["live_bytes"], 4096)

    def test_split_subjects_and_duplicate_sizes(self):
        parent, child = parse([
            "RDS content_browser 1 open 0", "RDS content_renderer 1 open 0",
            "RDS content_renderer 2 alloc 8192", "RDS content_renderer 3 alloc 8192",
            "RDS content_renderer 4 free 8192",
        ])
        self.assertEqual(parent["live_bytes"], 0)
        self.assertEqual((child["live_bytes"], child["peak_bytes"]), (8192, 16384))
        self.assertEqual(child["sizes"][0]["live"], 1)

    def test_incomplete_or_inconsistent_traces(self):
        for lines in [
            [], TRACE[1:], [TRACE[0], TRACE[3]], [TRACE[0], TRACE[0]],
            [TRACE[0], "RDS browser 2 free 4096"], [TRACE[0], "RDS browser 2 alloc 8"],
            [TRACE[0], "RDS browser 2 alloc 0"], TRACE[:2] + ["RDS browser 3 close 0"],
            [TRACE[0], "RDS browser bad"], ["RDS unknown 1 open 0"],
        ]:
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                parse(lines)
        with self.assertRaisesRegex(ValueError, "boundary"):
            parse(TRACE, through="missing literal")
        with self.assertRaisesRegex(ValueError, "boundary"):
            parse(TRACE, at_line=len(TRACE) + 1)


if __name__ == "__main__":
    unittest.main()
