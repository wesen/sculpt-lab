"""Run in sculpt-lab/source. List direct and thin archive inputs from the observed browser link."""
from collections import Counter
from pathlib import Path
import subprocess

ticket = Path(__file__).resolve().parents[1]
rsp = next(ticket.parents[1].glob('17/GENODE-010--*/sources/local/observed/browser.rsp'))
root = Path('depot/cproc/bin/x86_64/qt6_webengine/2026-10-27-a.build/qt6/webengine/spec/x86_64/src/core/RelWithDebInfo/x86_64/obj').absolute()
direct = {Path(x) for x in rsp.read_text().splitlines() if Path(x).is_relative_to(root)}
paths = set(direct)
for path in sorted(direct):
    if path.suffix == '.a':
        with path.open('rb') as archive:
            assert archive.read(8) == b'!<thin>\n'
        paths.update(map(Path,subprocess.check_output(['ar','t',path],text=True).splitlines()))
print('direct', Counter(p.suffix for p in direct))
print('including members', Counter(p.suffix for p in paths))
print('bytes',sum(p.stat().st_size for p in paths))
with (ticket/'sources/browser-inputs.tsv').open('w') as out:
    print('link_input','bytes','path_relative_to_obj',sep='\t',file=out)
    for p in sorted(paths):
        print('direct' if p in direct else 'archive',p.stat().st_size,p.relative_to(root),sep='\t',file=out)
