"""Derive within-clock comparisons. Host counters bracket the whole device."""
import csv
from pathlib import Path

root = Path(__file__).resolve().parents[2]
source = next(root.glob("GENODE-015--*/sources/04-rom/fills.csv"))
print("run,us_per_ack,copy_ms,device_bytes_per_payload_byte,mean_payload_bytes")
for r in csv.DictReader(source.open()):
    clock = int(r["tsc_khz"])
    count = int(r["packets"])
    size = int(r["copied"])
    print(r["run"], round(int(r["ack"]) * 1000 / clock / count, 2),
          round(int(r["copy"]) / clock, 2), round(int(r["block_reads_bytes"]) / size, 3),
          round(size / count), sep=",")
