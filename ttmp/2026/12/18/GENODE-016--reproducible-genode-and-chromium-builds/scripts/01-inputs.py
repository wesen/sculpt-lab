"""Summarize GENODE-015's captured link inputs. No build tree required."""
import csv
from pathlib import Path

root = Path(__file__).resolve().parents[2]
source = next(root.glob("GENODE-015--*/sources/browser-inputs.tsv"))
totals = {}
for row in csv.DictReader(source.open(), delimiter="\t"):
    key = (row["link_input"], Path(row["path_relative_to_obj"]).suffix)
    count, size = totals.get(key, (0, 0))
    totals[key] = count + 1, size + int(row["bytes"])
print("source,suffix,count,bytes")
for key, values in sorted(totals.items()):
    print(*key, *values, sep=",")
