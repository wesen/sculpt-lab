"""Offline check of the guest start document in a temporary host Chrome profile."""
import argparse
from pathlib import Path
from playwright.sync_api import sync_playwright, expect


def check(page, document, image):
    blocked = []

    def handle_request(route):
        if route.request.url in (document.as_uri(), document.with_suffix(".js").as_uri()):
            route.continue_()
        else:
            blocked.append(route.request.url)
            route.abort()

    page.route("**/*", handle_request)
    page.goto(document.as_uri())
    size = page.evaluate("() => [document.documentElement.scrollWidth,document.documentElement.scrollHeight]")
    print("Host Chrome only, document size", size)
    assert size == [960, 580]
    assert page.get_by_role("link").count() == 3
    assert page.get_by_text("Public browsing only.", exact=False).is_visible()
    print("Links", page.locator("a").evaluate_all("(links) => links.map(link => link.href)"))
    assert not blocked
    page.screenshot(path=image)
    query = page.get_by_role("searchbox")
    summary = page.get_by_text("Local browser test")
    controls = [query, page.get_by_role("button"), *page.get_by_role("link").all(), summary]
    for index, field in enumerate(controls, 1):
        page.keyboard.press("Tab")
        assert field.evaluate("(node) => node === document.activeElement")
        rect = field.bounding_box()
        x, y = (round(rect[axis] + rect[size] / 2) for axis, size in (("x", "width"), ("y", "height")))
        print("Tab", index, "content coordinates", x, y, field.evaluate("(node) => node.tagName"))
    summary.click()
    assert page.locator("#binding").inner_text() == "undefined"
    page.mouse.wheel(0, 580)
    field = page.get_by_label("Type a test word")
    expect(field).to_be_in_viewport()
    assert page.evaluate("() => window.scrollY") > 0
    field.click()
    page.keyboard.type("Sculpt")
    assert page.locator("#length").inner_text() == "6 characters"
    print("Local probe shows undefined and counts six typed characters after scrolling.")
    query.fill("Test query")
    with page.expect_request("https://en.wikipedia.org/w/index.php?search=Test+query"):
        query.press("Enter")
    assert blocked == ["https://en.wikipedia.org/w/index.php?search=Test+query"]
    print("Search submission intercepted locally. No requests sent to external destinations.")


args = argparse.ArgumentParser(description=__doc__)
args.add_argument("document", type=Path)
args.add_argument("image", type=Path)
opts = args.parse_args()
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True, chromium_sandbox=True)
    print("Host browser", browser.version)
    try:
        check(browser.new_page(viewport={"width": 960, "height": 580}), opts.document.resolve(), opts.image)
    finally:
        browser.close()
