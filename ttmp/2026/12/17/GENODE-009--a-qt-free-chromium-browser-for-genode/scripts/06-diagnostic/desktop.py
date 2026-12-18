"""Use the desktop host with the captured ICU key and trace root-module loading."""
from compile import early, private_change, src
import argparse

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--frames", action="store_true")
args = parser.parse_args()
snapshot = early / "wb03-snapshot"
out = early / "gen/desktop"
assert (snapshot / "revision").read_text().strip() == "cb4f7ebface7c4f0b2e1bd5e1a8c2cf27f27db4a"
if args.frames:
    updated = early / "wb04-snapshot"
    assert (updated / "revision").read_text().strip() == "fd838476d3088d3f2521dd732dc6593144372bd5"
    for name in ["browser_api.h", "toolbar.cc", "toolbar.h"]:
        assert (snapshot / "genode_browser" / name).read_bytes() == (updated / "genode_browser" / name).read_bytes()
    snapshot = updated

# Both the native wrapper and these GN sources must use this snapshot's
# Browser_view definition. No generated header is edited through a link.
host = early / "gen/frames" if args.frames else out
private_change(snapshot / "genode_browser/browser.cc", host / "browser.cc",
               "{base::DIR_ASSETS, base::DIR_EXE}",
               "{base::DIR_QT_LIBRARY_DATA, base::DIR_ASSETS, base::DIR_EXE}")
toolbar = (snapshot / "genode_browser/toolbar.cc").read_bytes()
if not (out / "toolbar.cc").is_file() or (out / "toolbar.cc").read_bytes() != toolbar:
    (out / "toolbar.cc").write_bytes(toolbar)

# Keep the stock explicit load for configurations without an existing root
# module. The fixture publishes only booleans and the slot count. It never
# prints pathnames, module configuration strings or certificate data.
probe = r'''    const bool roots_before = SECMOD_HasRootCerts();
    SECMODModule* existing = SECMOD_FindModule("Root Certs");
    const bool loaded = existing && existing->loaded;
    const bool builtins = loaded && existing->dllName &&
        base::FilePath(existing->dllName).BaseName().value() == "nssckbi.lib.so";
    const int slots = loaded ? existing->slotCount : 0;
    if (existing)
      SECMOD_DestroyModule(existing);
    const bool reuse = roots_before && builtins;
    std::fprintf(stderr, "web_browser NSS roots_before=%d named_loaded=%d builtins=%d slots=%d explicit_load=%d\n",
            roots_before, loaded, builtins, slots, !reuse);
    if (!reuse)
      LoadNSSModule("Root Certs", "nssckbi.lib.so", nullptr);
    std::fprintf(stderr, "web_browser NSS roots_after=%d\n", int(SECMOD_HasRootCerts()));'''
input_path = private_change(src / "crypto/nss_util.cc", out / "nss_input.cc",
                            '#include <memory>', '#include <cstdio>\n#include <memory>')
nss = private_change(input_path, out / "nss_util.cc",
                     '    LoadNSSModule("Root Certs", "nssckbi.lib.so", nullptr);', probe)
api = '''#include <cstdio>
#include <nss.h>
#include <pk11pub.h>
#include <secmod.h>
#include "base/files/file_path.h"
void CheckModuleApi() {
''' + probe.split("    if (!reuse)")[0] + "}\n"
(out / "nss_api.cc").write_text(api)
print("Desktop host revision", (snapshot / "revision").read_text().strip())
print("Root module probe", nss)
