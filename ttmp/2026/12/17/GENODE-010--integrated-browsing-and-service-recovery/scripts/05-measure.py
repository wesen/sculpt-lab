"""Read pixel coordinates on the known fixture. No image manipulation."""
from pathlib import Path
from PIL import Image

shots = Path(__file__).resolve().parents[1] / 'sources/screenshots'
for name, ox, oy, width in [
    ('chrome01-control-home', 0, 0, 1024),
    ('stream-live', 32, 114, 1024),
    ('wide01-control-home', 0, 0, 1476),
    ('qt-local-ready', 150, 192, 1476),
]:
    with Image.open(shots / (name + '.png')) as image:
        assert image.mode in ('RGB', 'RGBA')
        def rgb(x, y):
            return image.getpixel((ox+x, oy+y))[:3]
        background = (247,250,246)
        assert rgb(0,0) == background, name
        # Restrict to the fixture's heading line, excluding the lead and badge.
        ink = [x for x in range(width) if any(rgb(x,y) != background for y in range(88,141))]
        # Scan the two panels' central row and the network button's interior
        # off the label. Bounds are inclusive, ignoring rounded corners.
        def extent(s):
            return min(s), max(s), max(s)-min(s)+1
        def row(y, color, start=0):
            return extent([x for x in range(start,width) if rgb(x,y) == color])
        card = row(300, (16,56,67))
        button = row(425, (0,105,93), width//2)
        column = extent([y for y in range(360,485) if rgb(button[0]+20,y) == (0,105,93)])
        print(name, 'heading ink', extent(ink), 'card x', card, 'button x', button, 'button y', column)
