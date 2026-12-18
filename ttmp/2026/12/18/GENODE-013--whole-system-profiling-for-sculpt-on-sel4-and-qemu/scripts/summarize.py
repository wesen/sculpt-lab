"""Export selected boot measurements without browser console contents."""
import csv
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

ticket = Path(__file__).resolve().parents[1]
data = next(ticket.parents[1].glob('17/GENODE-010--*/sources/local/serial'))


def summarize(db):
    settings = json.loads(db.execute('select settings from run').fetchone()[0])
    marks = dict(db.execute('select mark,seconds from milestones'))
    tables = {r[0] for r in db.execute('select name from sqlite_master')}
    limit = db.execute("select min(us) from events where mark='init'").fetchone()[0]
    times = dict(db.execute("select line,us from events where line like 'PERF span=retype phase=% bits=12%'"))
    duration = (max(times.values()) - min(times.values())) / 1e6 if len(times)==2 else None
    stall = backup = compact = None
    if 'pressure' in tables:
        samples = list(db.execute('select us,cpu_us,backup_us from pressure where us<=? order by us',(limit,)))
        if len(samples)>1:
            a,b = samples[0],samples[-1]
            stall = round(100*(b[1]-a[1])/(b[0]-a[0]),2)
            if all(s[2] is not None for s in samples) and b[2]>=a[2]:
                backup = round((b[2]-a[2])/(b[0]-a[0]),2)
        compact = db.execute('select max(compact_stall)-min(compact_stall) from host where us<=?',(limit,)).fetchone()[0]

    def count(pattern):
        return db.execute('select count(*) from events where line like ?',('%'+pattern+'%',)).fetchone()[0]

    return dict(image=Path(settings['image']).name,cpus=settings['cpus'],
                backend='prealloc' if settings.get('prealloc') else 'memfd' if settings.get('memfd') else 'demand',
                init_s=marks.get('init'),retype12_s=duration,init_cpu_psi_pct=stall,
                init_backup_cores=backup,init_compaction_stalls=compact,
                web_start_s=marks.get('browser_start'),folio_s=marks.get('folio_frame'),
                web_frame_s=marks.get('browser_frame'),rom_ram_requests=count('child "depot_rom" requests resources: ram_quota=') - count('child "depot_rom" requests resources: ram_quota=0'),
                rom_ram_flushes=count('mapping cache full%-> depot_rom out of RAM'),
                rom_cap_flushes=count('mapping cache full%-> depot_rom out of CAP'),
                rom_selector_flushes=count('mapping cache full%-> depot_rom out of selector'),
                map_failures=count('_alloc_and_map failed'),registry_ram=count('stage=registry reason=ram'))


if __name__ == '__main__':
    writer = None
    for name in sys.argv[1:]:
        path = data / (name+'.db')
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
            row = dict(run=name,**summarize(db))
            if writer is None:
                writer = csv.DictWriter(sys.stdout,fieldnames=row,lineterminator='\n')
                writer.writeheader()
            writer.writerow(row)
