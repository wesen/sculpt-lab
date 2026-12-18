Controlled origin for GENODE-009 and GENODE-010

The synthetic sign-in is a browser behavior test. Everyone sees the same
public Demo visitor. The page contains no identity or password fields. Each
form submits an empty POST body to the same loopback origin. A fixed, public,
HTTP-only session cookie selects the page label after a 303 redirect. It grants
no access. Sign out clears the marker. The server stores only the next reply
number in memory and does not log requests, addresses, cookies or form data.

Start from a shell with ticket set to the absolute GENODE-009 directory.

    origin="$ticket/scripts/08-local-origin"
    tmux -L sculpt-lab new-session -d -s web-fixture \
        "python3 -uB '$origin/fixture.py' > '$ticket/sources/web-fixture.log' 2>&1"
    cat "$ticket/sources/web-fixture.log"

The server binds only 127.0.0.1. The OS selects an unused port. An optional
--port argument selects a known available port. Enter the printed QEMU guest
URL exactly, including http:// and the port. This assumes QEMU user networking
with the host alias 10.0.2.2 and a working Sculpt NIC route. Use a fresh
temporary browser profile. Send Ctrl+L to focus the native address bar.

1. Record the initial signed-out page and the server reply number.
2. Activate Sign in as Demo visitor by pointer or by Tab and Enter.
   Check Signed in and Present. Reload with Ctrl+R. The reply number should
   rise while the state remains signed in.
3. Use Request a new reply. The number should rise without navigation.
   Disconnect the guest uplink and request another reply. Record the actual
   outcome. A dropped packet may leave the browser waiting for its TCP timeout.
   Reconnect and confirm a subsequent request gets a larger reply number.
4. Sign out, reload and verify Signed out and Absent.
5. To check profile lifetime, sign in again, stop the browser and restart it
   with a new temporary profile. Visit the same URL and check Signed out.
6. Stop the test origin with tmux -L sculpt-lab send-keys -t web-fixture C-c

The JavaScript result reports the visible type of the local Genode binding.
It does not establish process isolation. This plain HTTP loopback test does
not qualify public DNS, HTTPS or access to any account.

Host-only test

The checker starts and closes its own server, requires Playwright and
/usr/bin/google-chrome, and permits only requests to that server. In tmux run

    /home/manuel/.pyenv/versions/3.11.4/bin/python -uB "$origin/check.py" \
        --images "$ticket/sources" > "$ticket/sources/web-fixture-check.log" 2>&1

Omit --images to leave the existing host previews untouched. The offline phase
uses the host browser's offline mode. The guest test must exercise the guest's
actual network path and retain separate screenshots.
