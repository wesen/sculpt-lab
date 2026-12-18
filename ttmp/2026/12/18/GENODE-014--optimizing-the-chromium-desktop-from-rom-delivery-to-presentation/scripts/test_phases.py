import sqlite3
import unittest
from phases import delta, transfers, union


class TestMeasurements(unittest.TestCase):
    def test_union(self):
        self.assertEqual(union([(24,30),(20,26),(22,23),(33,44)],21,35),11)
        self.assertEqual(union([],10,11),0)

    def test_counter(self):
        self.assertEqual(delta([[9],[10],[22]],0),13)
        for rows in ([[1]], [[2],[None]], [[8],[1],[11]]):
            self.assertIsNone(delta(rows,0))

    def test_transfer(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('create table events(id integer primary key, us, component, line)')
        def emit(t, line):
            db.execute("insert into events(us,component,line) values(?,'depot_rom',?)",(t,'PERF rom='+line))
        emit(10,'begin transfer=1 bytes=7 capacity=4')
        with self.assertRaisesRegex(ValueError, 'unfinished'):
            list(transfers(db))
        emit(21,'end transfer=1 copied=7 packets=2')
        self.assertEqual(list(transfers(db))[0]['packets'],2)
        emit(30,'begin transfer=1 bytes=7 capacity=4')
        with self.assertRaisesRegex(ValueError,'duplicate'):
            list(transfers(db))


if __name__ == '__main__':
    unittest.main()
