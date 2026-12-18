"""Generate the missing origin-trials interface with the captured protoc."""
from compile import early, legacy, src, workgen
import subprocess
import sys

rel = "components/origin_trials/proto"
proto = "db_trial_token.proto"
out = workgen / rel
out.mkdir(exist_ok=True, parents=True)
subprocess.run([sys.executable, "-B", src / "tools/protoc_wrapper/protoc_wrapper.py",
                proto, "--protoc", legacy / "host/protoc", "--proto-in-dir", src / rel,
                "--cc-out-dir", out], cwd=early, check=True)
for path in sorted(out.glob("db_trial_token.pb.*")):
    print(path.relative_to(early), path.stat().st_size)
