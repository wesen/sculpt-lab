"""Read-only viewer for local Genode ticket documents and screenshots."""
from functools import lru_cache
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
import threading
from urllib.parse import unquote, urlsplit

from bs4 import BeautifulSoup
from PIL import Image, UnidentifiedImageError

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]   # ttmp/YYYY/MM/DD/TICKET/scripts/gallery
PORT = 8844
DIRECTORIES = {'reference', 'design-doc', 'playbook', 'playbooks', 'design', 'various'}
render = threading.BoundedSemaphore(4)
index = {}
by_path = {}
catalog = b'[]'
version = ''


def candidates():
    # Walk the entire dated tree, skipping dependencies and generated docs.
    for ticket in ROOT.glob('[0-9][0-9][0-9][0-9]/[0-9][0-9]/[0-9][0-9]/GENODE-[0-9][0-9][0-9]--*'):
        if not ticket.is_dir() or ticket.resolve() != ticket:
            continue
        prefix = str(ticket / 'sources')
        for folder, dirs, files in os.walk(ticket):
            dirs[:] = [d for d in dirs if not d.startswith('.') and d != 'node_modules'
                       and (folder != str(ticket) or d in DIRECTORIES or d == 'sources')]
            sources = folder.startswith(prefix)
            for name in files:
                if name.startswith('.'):
                    continue
                if sources and name.lower().endswith('.png'):
                    kind = 'image'
                elif (not sources or folder == prefix) and name.lower().endswith('.md'):
                    kind = 'doc'
                else:
                    continue
                path = Path(folder, name)
                if not path.is_symlink():
                    yield ticket, path, kind


def title(path, kind):
    if kind == 'image':
        return path.stem.replace('_', ' ').replace('-', ' ')
    with path.open(encoding='utf-8', errors='replace') as f:
        header = f.read(4096)
    match = re.search(r'^(?:Title: *|# +)(.+)$', header, re.M)
    return match[1].strip().strip('"') if match else path.stem


def scan():
    global index, by_path, catalog, version
    entries, paths = {}, {}
    for ticket, path, kind in candidates():
        try:
            stat = path.stat()
            if not stat.st_size:
                continue
            key = sha256(str(path)[len(str(ROOT))+1:].encode()).hexdigest()[:24]
            old = index.get(key)
            if old and old['mtime'] == stat.st_mtime_ns and old['bytes'] == stat.st_size:
                entries[key] = old
            else:
                code, label = ticket.name.split('--', 1)
                row = dict(id=key, kind=kind, file=str(path.relative_to(ticket)),
                           ticket=code, project=label.replace('-', ' '), title=title(path, kind),
                           modified=int(stat.st_mtime*1000), bytes=stat.st_size)
                entries[key] = dict(path=path, mtime=stat.st_mtime_ns, bytes=stat.st_size, row=row)
            paths[path] = key
        except OSError:
            continue
    if entries != index:
        rows = sorted((f['row'] for f in entries.values()), key=lambda f: f['modified'], reverse=True)
        data = json.dumps(rows, separators=(',', ':')).encode()
        index, by_path, catalog, version = entries, paths, data, sha256(data).hexdigest()


def watch():
    delay = threading.Event()
    while not delay.wait(2):
        scan()


@lru_cache(maxsize=128)
def thumb(path, stamp):
    with render, Image.open(path) as image:
        image.thumbnail((192, 126))
        buf = BytesIO()
        image.convert('RGB').save(buf, 'JPEG', quality=84)
        return buf.getvalue()


def document(path):
    text = path.read_text(encoding='utf-8', errors='replace')
    text = re.sub(r'\A---\s*\n.*?\n---\s*\n', '', text, count=1, flags=re.S)
    with render:
        result = subprocess.run(['pandoc', '--sandbox', '-f', 'markdown-raw_html-raw_tex-smart',
                                 '-t', 'html5', '--no-highlight', '--wrap=none'],
                                input=text, capture_output=True, text=True, timeout=15, check=True)
    html = BeautifulSoup(result.stdout, 'html.parser')
    for node in html.find_all(True):
        for attr in list(node.attrs):
            if attr not in ('id', 'title', 'class', 'href', 'src', 'alt', 'start', 'colspan', 'rowspan'):
                del node[attr]
        for name in ('href', 'src'):
            if not node.has_attr(name):
                continue
            link = urlsplit(node.attrs.pop(name))
            if link.scheme or link.netloc:
                continue
            dest = Path(os.path.abspath(path.parent / unquote(link.path))) if link.path else path
            target = by_path.get(dest)
            if target:
                if name == 'src':
                    node[name] = '/image/' + target
                else:
                    node[name] = '#' + target + (('/' + link.fragment) if link.fragment else '')
    return str(html).encode()


class Viewer(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def respond(self, mime, data, immutable=False, status=200):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header('Cache-Control', 'private, max-age=86400' if immutable else 'no-store')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get('Host') not in (f'127.0.0.1:{PORT}', f'localhost:{PORT}'):
            return self.send_error(403)
        try:
            route = urlsplit(self.path).path
            if route in ('/favicon.svg', '/favicon.ico'):
                return self.respond('image/svg+xml', (HERE/'favicon.svg').read_bytes())
            if route == '/':
                return self.respond('text/html; charset=utf-8', (HERE/'index.html').read_bytes())
            if route in ('/app.js', '/app.css'):
                return self.respond('text/javascript' if route.endswith('.js') else 'text/css',
                                    (HERE/'dist'/route[1:]).read_bytes())
            if route == '/revision':
                return self.respond('application/json', json.dumps(version).encode())
            if route == '/index':
                return self.respond('application/json', catalog)
            _, op, key = route.split('/')
            entry = index[key]
            path = entry['path']
            if path.resolve() != path or not path.is_file():
                raise ValueError()
            if entry['row']['kind'] == 'image':
                if op == 'thumb':
                    return self.respond('image/jpeg', thumb(path, entry['mtime']), True)
                if op == 'image':
                    return self.respond('image/png', path.read_bytes(), '?' in self.path)
            elif op == 'doc':
                return self.respond('text/html; charset=utf-8', document(path))
            raise ValueError()
        except (BrokenPipeError, ConnectionResetError):
            return
        except (OSError, ValueError, KeyError, subprocess.SubprocessError, UnidentifiedImageError):
            return self.send_error(404)


if __name__ == '__main__':
    scan()
    threading.Thread(target=watch, daemon=True).start()
    print(f'Gallery on http://127.0.0.1:{PORT}/ · {len(index)} items', flush=True)
    ThreadingHTTPServer(('127.0.0.1', PORT), Viewer).serve_forever()
