"""Encode the original Home raster artwork as flat WinCE GDI paint spans."""

from struct import pack

from gd13my_raster_icons import rendered_icon


SYMBOLS = ('grid', 'search', 'previous', 'next', 'flag', 'home', 'play', 'pause')
PALETTE = ((91, 139, 180), (165, 199, 226), (239, 246, 255))
SIDE = 28


def rectangles(rows):
    active = {}
    for y, row in enumerate((*rows, ())):
        runs = []
        x = 0
        while x < len(row):
            if not row[x]:
                x += 1
                continue
            right = x + 1
            while right < len(row) and row[right]:
                right += 1
            runs.append((x, right-x))
            x = right
        next_active = {run: active.get(run,y) for run in runs}
        for (x,width), top in active.items():
            if (x,width) not in next_active:
                yield pack('<4B', x,top,width,y-top)
        active = next_active


def sprite(symbol):
    source = rendered_icon(symbol,SIDE)
    mask = []
    for red,green,blue,alpha in source.get_flattened_data():
        if alpha < 128:
            mask.append(-1)
            continue
        mask.append(min(range(len(PALETTE)),key=lambda i: sum(
            (a-b)**2 for a,b in zip((red,green,blue),PALETTE[i]))))
    result = bytearray()
    for tone in range(len(PALETTE)):
        spans = list(rectangles([
            [value==tone for value in mask[start:start+SIDE]] for start in range(0,len(mask),SIDE)
        ]))
        result.extend(pack('<B',len(spans)))
        result.extend(b''.join(spans))
    return result


def home_face_assets():
    directory = bytearray()
    body = bytearray()
    for symbol in SYMBOLS:
        directory.extend(pack('<H',len(body)))
        body.extend(sprite(symbol))
    return {'home_raster_directory':bytes(directory), 'home_raster_spans':bytes(body)}
