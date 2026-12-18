import sys,time
start=time.monotonic_ns()
with open("partial.tsv","xb",buffering=0) as out:
    for line in sys.stdin.buffer:
        out.write(str((time.monotonic_ns()-start)//1000).encode()+b"\t"+line)
