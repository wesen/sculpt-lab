"""Exercise joins against a synthetic supervisor lifetime and the old generic schema."""
from pathlib import Path
import io, sqlite3, sys, unittest
sys.path.insert(0,str(next(Path(__file__).resolve().parents[3].glob("17/GENODE-010--*/scripts/10-serial"))))
import serial_db as serial
import fleet_db as fleet

def trace(lines):
    db=sqlite3.connect(":memory:")
    db.executescript((serial.HERE/"schema.sql").read_text())
    text="".join(f"{i}\t[init -> runtime -> {s}\n" for i,s in enumerate(lines))
    serial.ingest(db,io.BytesIO(text.encode()),"tsv",observe=fleet.Fleet(db,0).observe)
    return db

class FleetTest(unittest.TestCase):
    def test_epoch(self):
        frame="fleet -> x_ui] PRESENT frame=1 rows=90 first=0 past=90 raster_us=41 publish_us=77"
        db=trace(["manager] Fleet x start epoch=1","manager] Fleet x ready epoch=1",frame,
                  "manager] Fleet x retired epoch=1",frame,"manager] Fleet x restart epoch=2",
                  "manager] Fleet x rpc ok us=55",frame,"manager] Fleet x ready epoch=2",
                  "manager] Fleet vault start epoch=3","other] Fleet vault ready epoch=3"])
        self.assertEqual(db.execute("select epoch,worker_us,frame_us,rpc_us from fleet_launch order by epoch").fetchall(),
                         [(1,1,2,None),(2,3,2,55),(3,None,None,None)])
        self.assertEqual(db.execute("select count(*) from fleet_events where epoch is null").fetchone(),(1,))
        self.assertEqual(db.execute("select count(*) from events").fetchone(),(11,))

    def test_latest(self):
        db=trace([])
        report="""state
+ child x | binary: js_service | version: 1 | id: 22
  + ram  | assigned: 64M | quota: 66751924 | used: 32648K | avail: 33320372
  + caps | assigned: 1024 | quota: 950 | used: 79 | avail: 871"""
        fleet.snapshot(db,"open",3,4,report)
        self.assertEqual(db.execute("select name,used_bytes,used_caps from fleet_latest").fetchone(),
                         ("x",32648*1024,79))
        with self.assertRaises(ValueError):
            fleet.snapshot(db,"partial",5,6,report.split("  + caps")[0])
        self.assertEqual(db.execute("select count(*) from fleet_latest").fetchone(),(1,))
        fleet.snapshot(db,"stopped",7,8,"state")
        self.assertEqual(db.execute("select count(*) from fleet_latest").fetchone(),(0,))
if __name__=="__main__": unittest.main()
