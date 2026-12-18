#!/usr/bin/env python3
"""Exercise all ingestion paths without launching a VM."""
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).with_name("serial_db.py")
SAMPLE = b"RDS browser 1 open 0\r\nRDS browser 2 alloc 4096\r\r\n[init -> runtime -> browser] probe nav=2 ms=920 net=-15\n"

class TestSerial(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def invoke(self, target, *args):
        return subprocess.check_output([sys.executable, "-B", TOOL, target, *args])

    def test_clock(self):
        source = self.root/"file.tsv"
        source.write_bytes(b"12\tfirst\n350012\tsecond\n")
        dest = self.root/"test.db"
        self.invoke(dest, "--tsv", source)
        with sqlite3.connect(dest) as db:
            self.assertEqual(db.execute("select silence_s from gaps where id=2").fetchone(), (0.35,))

    def test_plain(self):
        path = self.root/"log"
        path.write_bytes(SAMPLE + b"[init -> browser] RDS browser 3 alloc 4096\n")
        dest = self.root/"test.db"
        self.invoke(dest, "--log", path)
        with sqlite3.connect(dest) as db:
            self.assertEqual(db.execute("select count(us) from events").fetchone(), (0,))
            self.assertEqual(db.execute("select * from allocations").fetchall(), [("browser",4096,1,0,4096)])
            self.assertEqual(db.execute("select value from timing where key='net'").fetchone(), (-15,))

    def test_live(self):
        output = self.invoke(self.root, "--run", sys.executable, "-c",
                             "import sys;sys.stdout.buffer.write("+repr(SAMPLE)+")")
        self.assertIn(b"probe nav", output)
        self.assertNotIn(b"RDS", output)
        with sqlite3.connect(self.root/"latest.db") as db:
            self.assertEqual(db.execute("select count(us) from events").fetchone(), (3,))
            self.assertEqual(db.execute("pragma integrity_check").fetchone(), ("ok",))

if __name__ == "__main__":
    unittest.main()
