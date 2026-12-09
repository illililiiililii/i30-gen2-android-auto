"""Refine the verified .061 PC APP while retaining native layout and touch records."""

import argparse
from array import array
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from

from PIL import Image, ImageDraw, ImageOps

from retheme_gd13my_gcf import (
    AA_MENU_STATES, AA_UI, ARCHIVE_NAMES, AV, AV_CAMERA_RESOURCES, AV_PROTECTED_SHOTS,
    NAV, NAV_BUTTONS, PHONE, app_files, bitmap_layout, index_layout, read_ce_app,
    repack, validate_output_scope,
)
from retheme_gd13my_native_layout import panel, source_bitmap
from retheme_gd13my_native_navy import (
    AV_BUTTON, AV_HEADER, CONSENT_LIGHT, NAV_BUTTON, PHONE_BUTTON, PHONE_HEADER,
    UNTOUCHED_WORDS, blend,
)
from retheme_gd13my_remaining_ui import (
    ACTUAL_DESTINATION_STATES, AV_BODY, NAV_INPUT, NAV_TABS, PHONE_BODY,
    RADIO_PRESETS, bitmap_words, decode, glyph, transparent,
)

BASELINE = (
    '2e264aa661cee4f2badbe096ff9e956c12e5dff6d8f865690c6cacf1a1ba22e1',
    'a7e5d688c9cc7e3eb5448bec69378e451360539cc9ba32c6b541afb4b710e5db',
)
# Normal, pressed, disabled, selected. CE draws its own dark captions.
PAPER = (
    ((247, 249, 252), (220, 228, 238), (170, 190, 211), (249, 252, 255)),
    ((196, 218, 239), (171, 197, 224), (92, 143, 191), (217, 236, 252)),
    ((161, 170, 183), (144, 155, 170), (115, 136, 160), (180, 192, 206)),
    ((218, 238, 254), (177, 211, 242), (96, 165, 225), (225, 245, 255)),
)
DEEP = (16, 27, 41)
SLATE = (24, 39, 58)
DIVIDER = (60, 83, 108)
ACCENT = (129, 191, 241)
BLUE_INK = (18, 43, 71)
RADIO = (
    ((34, 51, 69), (24, 36, 52), (75, 101, 126), (104, 131, 158)),
    ((39, 69, 101), (30, 55, 83), (125, 180, 226), (146, 200, 240)),
    ((28, 41, 54), (23, 34, 47), (53, 72, 94), (76, 96, 119)),
    ((39, 71, 110), (26, 49, 79), (108, 176, 232), (137, 201, 248)),
)
NAV_MATTES = {973, 974, 1393, 1445, 2041, 2042, 2043, 2044}
NAV_UTILITY = {41: 0, 42: 1, 174: 3, **NAV_TABS}
AV_SOUNDS = {7: ('left', (57, 29)), 8: ('down', (87, 20)), 9: ('right', (57, 29)),
             10: ('up', (87, 20)), 16: ('left', (60, 28)), 17: ('right', (60, 28))}
RADIO_FACES = dict(RADIO_PRESETS) | {i: i < 46 for i in range(41, 52, 2)}
AV_PANELS = {28, *AV_BODY, 170, 520, 521, 523, 545, 547, 596, 601, 654}
PHONE_PANELS = {0, 17, 18, *PHONE_BODY, 252}
NAV_NO_PAPER = {172, 173, 584, 590, 1139, 1140, 1141, 2079, 2083}


def paper_palette(words, w, h, pitch):
    """Translate the previous construction's exact RGB565 face ramps only."""
    for y in range(h):
        row = (h - 1 - y) * pitch
        table = {}
        for (old_top, old_base, old_rim, old_inset), (top, base, rim, inset) in zip(CONSENT_LIGHT, PAPER, strict=True):
            table[blend(old_top, old_base, y, max(h - 1, 1))] = blend(top, base, y, max(h - 1, 1))
            table[blend(old_inset, old_rim, y, max(h - 1, 1))] = blend(inset, rim, y, max(h - 1, 1))
        table = {old: new for old, new in table.items() if old not in UNTOUCHED_WORDS}
        values = words[row:row + w]
        words[row:row + w] = array('H', (table.get(word, word) for word in values))
    return words


def calm_surface(source):
    """Reduce blue bloom on dark underlays, retaining baked bright legends."""
    # Use a table keyed by RGB565 so opaque corners on adjacent bitmaps match.
    pixels = bitmap_words(source)
    changed = array('H', (CALM[word] for word in pixels))
    return decode(changed, source.width, source.height, source.width)


def calm_word(word):
    if word in UNTOUCHED_WORDS:
        return word
    r = ((word >> 11) & 31) * 255 // 31
    g = ((word >> 5) & 63) * 255 // 63
    b = (word & 31) * 255 // 31
    if not (r <= g < b):
        return word
    # Fade the correction as the pixel approaches bright ink or a neutral
    # gray. Keep the blue component above green across all RGB565 steps.
    weight = min(54, (b - g) * 4, max(0, (171 - b) * 2))
    return blend((r, g, b), (min(g, r + 16), g, max(g, b - 22)), weight, 64)


CALM = array('H', (calm_word(word) for word in range(65536)))


def paper_face(source, state, icon=None):
    w, h = source.size
    face = Image.new('RGB', (w, h), transparent(source))
    panel(face, (1, 1, w - 1, h - 1), min(9, h // 5), *PAPER[state])
    drawing = ImageDraw.Draw(face)
    if state == 3:
        drawing.line((12, h - 5, w - 13, h - 5), fill=(57, 124, 183), width=2)
    if icon:
        ink = (76, 92, 111) if state == 2 else BLUE_INK
        glyph(drawing, icon, w // 2, h // 2, ink, weight=3)
    return face


def opaque_arrows(source, direction, size):
    if source.size != size:
        raise ValueError('Unexpected sound arrow frame geometry')
    w, h = source.size
    face = Image.new('RGB', source.size)
    for state in range(3):
        left, right = state * w // 3, (state + 1) * w // 3
        top, bottom = PAPER[state][:2]
        shade = ImageOps.colorize(Image.linear_gradient('L').resize((right - left, h)), top, bottom)
        face.paste(shade, (left, 0))
        glyph(ImageDraw.Draw(face), direction, (left + right) // 2, h // 2,
              (76, 92, 111) if state == 2 else BLUE_INK, weight=3)
    return face


def radio_presets(source, left):
    step, h = source.width // 4, source.height
    face = Image.new('RGB', source.size, transparent(source))
    for state, colors in enumerate(RADIO):
        x = state * step
        panel(face, (x + 10, 16, x + step - 11, h - 16), 13, *colors)
        # The native number sprite is anchored on this end of each cell.
        badge = x + (step - 56 if left else 56)
        draw = ImageDraw.Draw(face)
        draw.rounded_rectangle((badge - 22, h // 2 - 21, badge + 22, h // 2 + 21), 8,
                               fill=(35, 56, 81) if state != 2 else (26, 43, 62),
                               outline=colors[2])
        if state == 3:
            draw.line((x + 22, h - 21, x + step - 23, h - 21), fill=ACCENT, width=2)
    return face


def navigation(data):
    changes = {}
    for number in NAV_MATTES | set(NAV_BUTTONS) | set(AA_MENU_STATES) | set(ACTUAL_DESTINATION_STATES) | {1028}:
        source = source_bitmap(data, number)
        changes[number] = calm_surface(source)
    # Refine the settings information area inside its native drawing bounds.
    settings = changes[2044]
    draw = ImageDraw.Draw(settings)
    draw.line((143, 89, 142, 468), fill=DIVIDER)
    for y in (212, 341):
        draw.line((197, y, 611, y), fill=DIVIDER)
    for number, state in NAV_UTILITY.items():
        changes[number] = paper_face(source_bitmap(data, number), state)
    for first, state in ((2057, 2), (2059, 0), (2061, 1)):
        for number, direction in ((first, 'down'), (first + 1, 'up')):
            changes[number] = paper_face(source_bitmap(data, number), state, direction)
    return changes


def media_layout(source, kind):
    if source.size != (800, 327):
        raise ValueError('Unexpected media layout region')
    image = Image.new('RGB', source.size, DEEP)
    draw = ImageDraw.Draw(image)
    draw.line((0, 1, 800, 1), fill=DIVIDER)
    if kind == 'dmb':
        # A native TV backdrop is shared with the channel list. A baked
        # antenna behind the list shows through the gaps between empty rows.
        # The live tuner renders its own status and video.
        return image
    if kind == 'media':
        # Keep the native center text lane clear. Remove the previous floating
        # card around the dynamic caption and use a quiet single baseline.
        glyph(draw, 'media', 400, 104, ACCENT, weight=3)
        draw.line((240, 232, 559, 232), fill=DIVIDER)
    elif kind == 'list':
        draw.rectangle((20, 18, 779, 307), fill=SLATE, outline=DIVIDER)
        draw.line((20, 18, 20, 307), fill=ACCENT, width=2)
    else:
        draw.rectangle((25, 16, 774, 310), fill=SLATE, outline=DIVIDER)
    return image


def entertainment(data, path):
    changes = {}
    numbers = AV_HEADER | AV_PANELS if path == AV else PHONE_HEADER | PHONE_PANELS
    for number in numbers:
        source = source_bitmap(data, number)
        if number in (AV_BODY if path == AV else PHONE_BODY):
            kind = (AV_BODY if path == AV else PHONE_BODY)[number]
            changes[number] = media_layout(source, kind)
        else:
            changes[number] = calm_surface(source)
    if path == AV:
        for number, side in RADIO_FACES.items():
            changes[number] = radio_presets(source_bitmap(data, number), side)
        for number, (direction, size) in AV_SOUNDS.items():
            changes[number] = opaque_arrows(source_bitmap(data, number), direction, size)
        # The native tuner draws the unit partly outside its 220px center
        # sprite. An edge-free readout eliminates the split behind its text.
        central = Image.new('RGB', (220, 327), DEEP)
        draw = ImageDraw.Draw(central)
        draw.line((55, 235, 164, 235), fill=DIVIDER, width=2)
        changes[28] = central
    return changes


def apply_family(data, path):
    index, count, start, shots = index_layout(data)
    changed = bytearray(data)
    if path == NAV:
        artwork = navigation(data)
        controls = NAV_BUTTON - set(NAV_INPUT) - NAV_NO_PAPER
    else:
        artwork = entertainment(data, path)
        controls = AV_BUTTON if path == AV else PHONE_BUTTON
    protected = set()
    modified = []
    for number in sorted(set(artwork) | controls):
        if number >= count:
            raise ValueError(f'Unknown resource {path}:{number}')
        entry = index + number * 20
        if path == AV and (number in AV_CAMERA_RESOURCES
                           or any(data[entry:entry + 16] in shots[i] for i in AV_PROTECTED_SHOTS)):
            protected.add(number)
            if number in artwork:
                raise ValueError(f'Art overlaps known protected camera resource {number}')
            continue
        offset = start + unpack_from('<I', data, entry + 16)[0]
        layout = bitmap_layout(data, offset)
        if layout is None:
            raise ValueError(f'Expected native RGB565 resource {path}:{number}')
        left, right, w, h, pitch = layout
        words = array('H')
        words.frombytes(data[left:right])
        if number in artwork:
            image = artwork[number]
            if image.size != (w, h):
                raise ValueError(f'Resource extent changed: {path}:{number}')
            new = bitmap_words(image)
            for row in range(h):
                words[row * pitch:row * pitch + w] = new[row * w:(row + 1) * w]
        else:
            paper_palette(words, w, h, pitch)
        if words.tobytes() != data[left:right]:
            changed[left:right] = words.tobytes()
            modified.append(number)
    covered = [i for i, shot in enumerate(shots) if any(data[index + n * 20:index + n * 20 + 16] in shot for n in modified)]
    if changed[:start] != data[:start] or not modified:
        raise ValueError(f'Bad GCF extent or empty update: {path}')
    return bytes(changed), {'bitmaps': modified, 'referencing_shots': covered,
                            'shot_count': len(shots), 'protected': sorted(protected)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--aa-ui', type=Path, required=True)
    args = parser.parse_args()
    target = validate_output_scope(args.output)
    hdr, volume = ((args.baseline / name).read_bytes() for name in ARCHIVE_NAMES)
    if tuple(sha256(part).hexdigest() for part in (hdr, volume)) != BASELINE:
        raise ValueError('Expected the approved 94cd464 native APP')
    members = dict(app_files(hdr, volume))
    changed, coverage = {}, {}
    for path in (NAV, AV, PHONE):
        changed[path], coverage[path] = apply_family(members[path], path)
    for path, dll in AA_UI.items():
        changed[path] = read_ce_app(args.aa_ui / Path(path).name, dll=dll)
    package = repack(hdr, volume, changed)
    target.mkdir(parents=True, exist_ok=False)
    for name, data in zip(ARCHIVE_NAMES, package, strict=True):
        (target / name).write_bytes(data)
    print(json.dumps({'coverage': coverage,
                      'installed_delta': sum(len(data) - len(members[path]) for path, data in changed.items()),
                      'archive_delta': len(package[1]) - len(volume),
                      'sha256': {name: sha256(data).hexdigest() for name, data in zip(ARCHIVE_NAMES, package, strict=True)}},
                     indent=2))


if __name__ == '__main__':
    main()
