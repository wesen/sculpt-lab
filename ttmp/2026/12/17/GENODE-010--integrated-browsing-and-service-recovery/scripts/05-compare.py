"""Build a portable offline comparison from original screenshots, without resampling."""
from pathlib import Path
from html import escape
from base64 import b64encode
import struct
import sys

sources = Path(__file__).resolve().parents[1] / 'sources'
offline = '--embed' in sys.argv
pages = []
def figure(name, title, w, h, x=0, y=0):
    path = Path('screenshots') / (name + '.png')
    data = (sources/path).read_bytes()
    width, height = struct.unpack('>II',data[16:24])
    assert (width,height) == ((1920,1080) if x else (w,h))
    url = 'data:image/png;base64,' + b64encode(data).decode() if offline else str(path)
    style = f'width:{100*width/w}%;left:{-100*x/w}%;top:{-100*y/h}%'
    return f"""<figure><figcaption>{escape(title)}</figcaption>
      <div style="aspect-ratio:{w}/{h}"><img style="{style}" src="{url}" alt="{escape(name)}"></div>
    </figure>"""

def pair(title, note, host, guest, qt=False):
    w,h,x,y = (1476,768,150,192) if qt else (1024,932,32,114)
    left=figure(host, 'Chrome 138 · Linux', w,h)
    right=figure(guest, ('Falkon · QtWebEngine' if qt else 'Web · Chromium without Qt')+' · seL4', w,h,x,y)
    i=len(pages)+1
    pages.append(f"""<section id="pair{i}" style="--width:{w}px">
    <header><h2>{escape(title)}</h2> <small>{w} × {h} px</small></header>
    <p>{escape(note)}</p>
    <input type="checkbox" id="overlay{i}"><label for="overlay{i}">Overlay guest on host</label>
    <input type="checkbox" id="full{i}" class="full"><label for="full{i}">Original size</label>
    <div class="scroll"><article>{left}{right}</article></div></section>""")

pair('Local test · Web', 'The button occupies x 552–945 and y 402–447 in both images. Heading ink spans 426 and 434 pixels. Reply counters change on each visit.',
     'chrome01-control-home','stream-live')
pair('Local test · Falkon', 'The button occupies x 778–1184 and y 402–447 in both images. Heading ink spans 426 and 435 pixels.',
     'wide01-control-home','qt-local-ready',True)
pair('Amazon · Homepage', 'Different visits. Both rendered the promotional strip and the category cards. The native guest reserves space for a scrollbar. Compare the header and the right edge.',
     'chrome01-amazon-home','heap-ps2-storefront')
pair('Amazon · Search results', 'The query was raspberry pi pico. The host DOM contained 16 results. The guest painted the 1–16 range, filters, product photos, ratings and prices.',
     'chrome01-amazon-submitted','heap-search-first-link')
pair('Amazon · Different responses', 'Host Chrome received a continuation screen. Falkon timed out first, then painted the storefront on reload. A pixel difference here cannot establish a CSS defect.',
     'wide01-amazon-home','qt-public2',True)
pair('Wikipedia · Microkernel', 'Compare the article heading, paragraph wrapping and diagram. Remote pages can vary between visits.',
     'chrome01-wiki-home','microkernel-settled')
html = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Chromium on seL4 · Browser comparison</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;padding:3vw;font:16px/1.5 system-ui;color:#163334;background:#f6f8f6}
h1,h2{line-height:1.1;letter-spacing:-.04em}h1{font-size:clamp(30px,4vw,56px);margin:12px 0}h2{margin:0}
p{max-width:78ch;margin:12px 0 20px}section{margin:34px 0;padding-top:24px;border-top:1px solid #becdc9}
header,article{display:flex;align-items:center;justify-content:space-between;gap:16px}
small,figcaption,strong{font:bold 14px system-ui;color:#146759}input{accent-color:#00695d}label{cursor:pointer;margin-right:20px}
.scroll{overflow:auto;margin-top:10px}article{position:relative}figure{margin:0;flex:1;min-width:0}
figure div{overflow:hidden;position:relative;background:white}img{display:block;position:absolute}figcaption{padding:6px 0}
.full:checked~.scroll article{width:calc(2 * var(--width) + 16px)}
section>input:first-of-type:checked~.scroll article{display:block}
section>input:first-of-type:checked~.scroll article figure+figure{position:absolute;inset:0}
section>input:first-of-type:checked~.scroll article figure+figure div{opacity:.5}
section>input:first-of-type:checked~.scroll article figure+figure figcaption{text-align:right}
section>input:first-of-type:checked~.full:checked~.scroll article{width:var(--width)}
@media(max-width:700px){article{display:block}header{align-items:start}small{flex:none}figcaption{font-size:12px}
section>input:first-of-type:checked~.scroll article figure+figure figcaption{visibility:hidden}}
</style>
<main><strong>GENODE-010 &nbsp; / &nbsp; 17 December 2026</strong>
<h1>Chromium on seL4</h1><p>Each pair uses the same content dimensions. The guest view excludes window decorations. Overlay uses 50% opacity so that both captures remain visible. Select original size to compare one image pixel per CSS pixel at 100% browser zoom.</p>
""" + '\n'.join(pages) + '</main></html>\n'
outfile = sources / ('local/browser-comparison.html' if offline else 'browser-comparison.html')
outfile.write_text(html)
print(outfile.name, len(pages), 'pairs', outfile.stat().st_size, 'bytes')
