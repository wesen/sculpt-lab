#!/usr/bin/env python3
"""Check the synthetic fixture in a fresh sandboxed host Chrome context."""
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread
import argparse
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from fixture import Fixture


def check_http(server):
    # Exercise the same host header that QEMU user networking forwards.
    host = server.hosts[1]
    for method, path, headers, body, status in (
        ("GET", "/", {"Host": host}, None, 200),
        ("GET", "/unknown", {"Host": host}, None, 404),
        ("POST", "/sign-in", {"Host": host}, b"", 403),
        ("POST", "/sign-in", {"Host": host, "Origin": "http://" + host}, b"x", 400),
        ("POST", "/sign-in", {"Host": host, "Origin": "http://" + host}, b"", 303),
    ):
        connection = HTTPConnection(*server.server_address)
        try:
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            assert response.status == status
            assert response.getheader("Cache-Control") == "no-store"
            if status == 303:
                assert response.getheader("Location") == "/"
            response.read()
        finally:
            connection.close()
    print("QEMU host header accepted, paths restricted, only same-origin empty forms accepted.")


def check_browser(browser, url, images):
    viewport = {"width": 960, "height": 580}
    errors = []
    posts = []

    def open_context():
        context = browser.new_context(viewport=viewport)

        def guard(route):
            if route.request.url.startswith(url):
                route.continue_()
            else:
                errors.append("unexpected destination")
                route.abort()

        context.route("**/*", guard)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append("script error"))
        page.on("console", lambda msg: errors.append("CSP error") if "Content Security Policy" in msg.text else None)

        def observe(response):
            request = response.request
            if request.method == "POST":
                posts.append((urlsplit(request.url).path, not request.post_data, response.status,
                              response.headers.get("location")))

        page.on("response", observe)
        page.goto(url)
        return context, page

    def state(page, active):
        expect(page.locator("#status")).to_have_text("Signed in" if active else "Signed out")
        expect(page.locator("#marker")).to_have_text("Present" if active else "Absent")
        expect(page.locator("#binding")).to_have_text("undefined")
        assert page.locator("input, textarea, select").count() == 0
        assert page.locator("html").evaluate("(el) => [el.scrollWidth, el.scrollHeight]") == [960, 580]

    context, page = open_context()
    state(page, False)
    if images:
        page.screenshot(path=images / "fixture-host.png")
    page.keyboard.press("Tab")
    expect(page.locator("form button")).to_be_focused()
    page.keyboard.press("Enter")
    state(page, True)
    if images:
        page.screenshot(path=images / "fixture-signed-in-host.png")
    page.reload()
    state(page, True)
    print("No input fields, keyboard sign-in, redirect and signed-in reload verified at 960 by 580.")
    before = int(page.locator("#number").inner_text())
    context.set_offline(True)
    page.locator("#ping").click()
    expect(page.locator("#result")).to_have_text("Request failed")
    context.set_offline(False)
    page.locator("#ping").click()
    expect(page.locator("#result")).to_have_text("Server reply")
    assert int(page.locator("#number").inner_text()) > before
    print("Host browser offline mode caused a visible failure. Reconnection yielded a fresh reply.")
    page.get_by_role("button", name="Sign out").click()
    state(page, False)
    page.reload()
    state(page, False)
    page.get_by_role("button", name="Sign in as Demo visitor").click()
    state(page, True)
    context.close()
    context, page = open_context()
    state(page, False)
    context.close()
    assert posts == [(path, True, 303, "/") for path in ("/sign-in", "/logout", "/sign-in")]
    assert not errors, errors
    print("Three empty form POSTs returned 303 to /. Logout survived reload. A fresh profile started signed out.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", type=Path, help="existing directory for two host-only previews")
    args = parser.parse_args()
    with Fixture() as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            check_http(server)
            with sync_playwright() as playwright:
                chrome = playwright.chromium.launch(
                    executable_path="/usr/bin/google-chrome", headless=True, chromium_sandbox=True)
                try:
                    print("Host Chrome", chrome.version)
                    check_browser(chrome, "http://" + server.hosts[0] + "/", args.images)
                finally:
                    chrome.close()
        finally:
            server.shutdown()
            thread.join()
