"""Archive the GENODE-015 lab state or verify it without modifying the input clones."""
import argparse
from contextlib import contextmanager
import csv
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import tempfile

ticket = Path(__file__).resolve().parents[1]
project = ticket.parents[4]
start = "04b91c7ceea7d36290453a13e980454950d7ec70"
tip = "d5a346015442c0ef6f351ff1077543fd8022639b"
archive = ticket / "sources/patches"


def git(repo, *args, data=None):
    return subprocess.check_output(["git", "-C", repo, *args], input=data)


def rev(repo, name):
    return git(repo, "rev-parse", "--verify", name).decode().strip()


@contextmanager
def scratch(repo):
    # A private index and object directory keep the donor checkout read-only.
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["git", "init", "--bare", "-q", tmp], check=True)
        objects = git(repo, "rev-parse", "--path-format=absolute", "--git-path", "objects")
        (Path(tmp) / "objects/info/alternates").write_bytes(objects)
        yield Path(tmp)


def apply(tmp, patch):
    git(tmp, "apply", "--cached", "--whitespace=nowarn", "-", data=patch)
    return git(tmp, "write-tree").decode().strip()


def deps(source, *, exporting=False):
    port = next((source / "contrib").glob("sel4-*/src/kernel/sel4"))
    qt = source / "depot/cproc/src/qt6_webengine/2026-10-27-a/src/lib/qt6_webengine"
    inputs = {
        "html-control": source.parent / "html-control" if exporting else source,
        "morbo": source / "build/boot/morbo",
        "qt6-webengine": qt,
        "sel4-port": port,
        "sel4-clock": port,
        "sel4-pilot": ticket / "sources/local/memory/sel4",
        "sel4-reset8": ticket / "sources/local/memory8/sel4",
        "sel4-reset12": ticket / "sources/local/memory12/sel4",
    }
    if exporting:
        inputs["sel4-clock"] = next(ticket.parent.glob("GENODE-014--*/sources/local/sel4"))
    else:
        # Only the pristine seL4 commit is needed for every kernel variant.
        for name in inputs:
            if name.startswith("sel4-"):
                inputs[name] = port
    return inputs


def diff(repo, *revisions):
    return git(repo, "diff", "--no-ext-diff", "--no-textconv", "--no-renames",
               "--binary", "--full-index", *revisions, "--")


def save(root, name, data):
    path = root / name
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("xb") as out:
        out.write(data)


def export(source, root):
    # Exclusive creation. Never overwrite the reviewed archive.
    root.mkdir()
    history = ["patch\tparent\tcommit\ttree\tsubject"]
    parent = start
    commits = git(source, "rev-list", "--reverse", start + ".." + tip).decode().splitlines()
    for n, commit in enumerate(commits, 1):
        if git(source, "show", "-s", "--format=%P", commit).decode().strip() != parent:
            raise ValueError("Expected the linear sculpt-source history at " + commit)
        path = f"genode/{n:03}-{commit[:12]}.patch"
        save(root, path, diff(source, parent, commit))
        subject = git(source, "show", "-s", "--format=%s", commit).decode().strip()
        history.append("\t".join([path, parent, commit, rev(source, commit+"^{tree}"), subject]))
        parent = commit
    save(root, "series.tsv", ("\n".join(history)+"\n").encode())
    files = git(source, "diff", "--numstat", "--no-renames", start, tip)
    save(root, "changed-files.tsv", b"added\tdeleted\tpath\n" + files)
    for name in git(source, "ls-tree", "-r", "--name-only", tip,
                    "repos/gems/experiments", "repos/base-sel4/patches").decode().splitlines():
        if name.endswith(".patch"):
            save(root, "raw/"+name, git(source, "show", tip+":"+name))
    variants = ["patch\tbase\tresult_tree"]
    for label, repo in deps(source, exporting=True).items():
        base = rev(repo, "HEAD")
        patch = diff(repo, base)
        path = "variants/" + label + ".patch"
        with scratch(repo) as tmp:
            git(tmp, "read-tree", base)
            tree = apply(tmp, patch)
            # Compare every reconstructed changed blob to the original working file.
            for name in git(repo, "diff", "--name-only", base).decode().splitlines():
                if git(tmp, "show", ":"+name) != (repo/name).read_bytes():
                    raise ValueError("Reconstructed file differs at " + name)
        save(root, path, patch)
        variants.append("\t".join([path, base, tree]))
    save(root, "variants.tsv", ("\n".join(variants)+"\n").encode())
    vendor = deps(source)["qt6-webengine"] / "patches-issue440"
    shutil.copytree(vendor, root / "vendor/patches-issue440")
    # Include the existing research patches in the integrity check at their original paths.
    paths = [p for p in root.rglob("*") if p.is_file()]
    paths += [project/p for p in git(project, "ls-files", "*.patch", "*.diff").decode().splitlines()
              if not (project/p).is_relative_to(archive)]
    entries = []
    for p in paths:
        name = str(p.relative_to(root)) if p.is_relative_to(root) else "project/"+str(p.relative_to(project))
        entries.append(f"{sha256(p.read_bytes()).hexdigest()}  {name}")
    save(root, "SHA256SUMS", ("\n".join(sorted(entries))+"\n").encode())


def rows(root, name):
    with (root/name).open() as f:
        return list(csv.DictReader(f, delimiter="\t"))


def verify(root, genode, lab):
    entries = (root / "SHA256SUMS").read_text().splitlines()
    for line in entries:
        digest, name = line.split("  ", 1)
        path = project/name[8:] if name.startswith("project/") else root/name
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Digest mismatch at " + name)
    print("Verified SHA-256 entries", len(entries))
    with scratch(genode) as tmp:
        git(tmp, "read-tree", start)
        parent = start
        history = rows(root, "series.tsv")
        for row in history:
            tree = apply(tmp, (root/row["patch"]).read_bytes())
            if parent != row["parent"] or tree != row["tree"]:
                raise ValueError("History mismatch at " + row["patch"])
            parent = row["commit"]
        if parent != tip:
            raise ValueError("Series ended before the pinned commit")
        for p in (root/"raw").rglob("*.patch"):
            if git(tmp, "show", ":"+str(p.relative_to(root/"raw"))) != p.read_bytes():
                raise ValueError("Raw patch differs at " + str(p))
        print("Replayed Genode trees", len(history), "final", tree)
    if lab:
        donors = deps(lab)
        for row in rows(root, "variants.tsv"):
            patch = root / row["patch"]
            with scratch(donors[patch.stem]) as tmp:
                git(tmp, "read-tree", row["base"])
                if apply(tmp, patch.read_bytes()) != row["result_tree"]:
                    raise ValueError("Variant differs at " + patch.name)
                print("Replayed", patch.name)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("genode", type=Path, help="Git checkout containing the Sculpt 26.10 base commit")
    cli.add_argument("--lab", type=Path, help="prepared sculpt-lab/source for dependency variants")
    cli.add_argument("--export", type=Path, help="create a new directory from the original lab snapshot")
    args = cli.parse_args()
    if args.export:
        if not args.lab:
            cli.error("--export requires --lab")
        export(args.lab.resolve(), args.export)
    verify(args.export or archive, args.genode, args.lab.resolve() if args.lab else None)
