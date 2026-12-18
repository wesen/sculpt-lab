"""Compare this GN graph's direct browser inputs to the stock Headless link."""
import argparse
from pathlib import Path


def rule_inputs(line):
    # In the pinned GN output each link edge is one physical line. The
    # explicit inputs precede implicit or order-only Ninja dependencies.
    return line.partition("|")[0].split()[3:]


def link_edge(rules, kind):
    declaration, = (line for line in rules.splitlines() if f": {kind} " in line)
    return rule_inputs(declaration)


args = argparse.ArgumentParser(description=__doc__)
args.add_argument("out", type=Path)
out = args.parse_args().out
shell_rule = (out / "obj/headless/headless_shell.ninja").read_text()
browser_rule = (out / "obj/genode_browser/browser.ninja").read_text()
shell = link_edge(shell_rule, "link")
browser = link_edge(browser_rule, "alink")
stock_archives = {name for name in shell if name.endswith(".a")}
archives = {}
for path in (out / "obj").rglob("*.ninja"):
    for line in path.read_text().splitlines():
        if line.startswith("build ") and ": alink " in line:
            name = line.split(" ", 2)[1].removesuffix(":")
            if name in stock_archives:
                archives[name] = rule_inputs(line)
assert set(archives) == stock_archives
stock = [obj for name in shell for obj in archives.get(name, [name])]
for objects in (stock, browser):
    assert all(name.endswith(".o") for name in objects)
    assert len(set(objects)) == len(objects)
stock_only = set(stock).difference(browser)
browser_only = set(browser).difference(stock)
print("Stock Headless direct objects", len(shell) - len(archives), "archives", len(archives))
print("Distinct objects after expansion, stock", len(stock), "browser", len(browser))
print("Shared objects", len(set(stock).intersection(browser)))
print("Stock only", *sorted(stock_only))
print("Browser only", *sorted(browser_only))
print("Stock external library flags", next(line.strip() for line in shell_rule.splitlines() if line.startswith("  libs =")))
assert stock_only == {"obj/headless/headless_shell/headless_shell_main.o"}
assert browser_only == {"obj/genode_browser/browser/browser.o", "obj/genode_browser/browser/toolbar.o"}
print("Checks GN inputs only. A static linker may extract a subset of archive members.")
