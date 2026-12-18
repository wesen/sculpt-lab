"""Instrument startup in a private copy while keeping the first binary available."""
from compile import early, source, src


def change(text, needle, replacement):
    assert text.count(needle) == 1, needle
    return text.replace(needle, replacement)


def checkpoint(text, needle, message):
    line = '  std::fprintf(stderr, "web_browser startup ' + message + '\\n");\n'
    return change(text, needle, line + needle)


def output(name, text):
    path = early/"gen/startup"/name
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file() or path.read_text() != text:
        path.write_text(text)
    print(path.relative_to(early), path.stat().st_size)


host = source("genode_browser/browser.cc").read_text()
host = change(host, "#include <cstdio>", """#include <cstdio>
#include <cerrno>
#include <cstdlib>
#include <limits.h>
#include <sys/stat.h>
#include <unistd.h>""")
host = change(host, '"--no-system-proxy-config-service",',
              '"--enable-logging=stderr", "--no-system-proxy-config-service",')
host = checkpoint(host, "  base::CommandLine::Init(argc, argv);", "entry")
host = change(host, """  if (!base::PathService::Override(base::DIR_QT_LIBRARY_DATA, assets) ||
      !base::PathService::Override(base::DIR_ASSETS, assets) ||
      !base::PathService::Override(base::DIR_EXE, assets))
    return 1;""", r"""  char absolute[PATH_MAX];
  struct stat info {};
  const int present = ::access("/assets", F_OK);
  const int present_error = present == 0 ? 0 : errno;
  const bool directory = ::stat("/assets", &info) == 0 && S_ISDIR(info.st_mode);
  const bool resolved = ::realpath("/assets", absolute);
  const int path_error = resolved ? 0 : errno;
  std::fprintf(stderr, "web_browser startup assets access=%d errno=%d directory=%d realpath=%d errno=%d\n",
               present, present_error, directory, resolved, path_error);
  for (const int key : {base::DIR_QT_LIBRARY_DATA, base::DIR_ASSETS, base::DIR_EXE}) {
    if (!base::PathService::OverrideAndCreateIfNeeded(
            key, assets, /*is_absolute=*/true, /*create=*/false)) {
      std::fprintf(stderr, "web_browser startup path registration failed key=%d\n", key);
      return 1;
    }
  }""")
host = checkpoint(host, "  genode_browser::Browser host(*view);", "construct host")
host = checkpoint(host, "  auto browser = std::make_unique<headless::HeadlessBrowserImpl>(", "construct Headless")
host = change(host, "  return content::ContentMain(std::move(params));", r"""  std::fprintf(stderr, "web_browser startup enter ContentMain\n");
  const int result = content::ContentMain(std::move(params));
  std::fprintf(stderr, "web_browser startup ContentMain returned %d\n", result);
  return result;""")
host = checkpoint(host, "    auto* context = browser->CreateBrowserContextBuilder()", "create browser context")
host = checkpoint(host, "    auto* tab = context->CreateWebContentsBuilder()", "create tab")
host = checkpoint(host, "    auto* page = headless::HeadlessWebContentsImpl::From(tab);", "attach tab")
output("browser.cc", host)

delegate = (src/"headless/lib/headless_content_main_delegate.cc").read_text()
delegate = "#include <cstdio>\n" + delegate
for token, message in [
        ("  // The DevTools remote debugging pipe", "basic startup"),
        ("  InitCrashReporter(command_line);", "pre-sandbox"),
        ("  InitApplicationLocale(command_line);", "resource packs open"),
        ("  if (!HandleCommandLineSwitches", "parse switches"),
        ("  browser_->SetOptions(builder.Build());", "options accepted"),
        ("  if (absl::holds_alternative<InvokedInChildProcess>", "early initialization")]:
    delegate = checkpoint(delegate, token, message)
output("headless_content_main_delegate.cc", delegate)
