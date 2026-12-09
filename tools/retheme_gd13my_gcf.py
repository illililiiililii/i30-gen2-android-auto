"""Build a separate visual-only .061 APP candidate from the sealed PC package."""

import argparse
from array import array
from hashlib import md5, sha256
import json
from math import hypot
from pathlib import Path
from struct import pack_into, unpack_from
import sys
import zlib

from build_gd13my_app_archive import ARCHIVE_NAMES, descriptor, validate_output_scope
from build_gd13my_aa_lab import read_ce_app
from build_gd13my_diska import app_files
from extract_spd import read_members
from gd13my_menu_art import TRANSPARENT, stroke
from gd13my_release_preflight import FROZEN_HEADER, FROZEN_VOLUME
from patch_gd13my_settings import patch_navigation

NAV = '/Application/NAVI/nfdNaviGui_lit.gcf'
NAVI_EXE = '/Application/NAVI/GDdNavi.exe'
AV = '/Application/Av/RBMedia_lit.gcf'
PHONE = '/Application/BT/DHABIGGUI_lit.gcf'
NAV_BACKDROP = 973
PAGE_BACKDROPS = {NAV: {973, 974}, AV: {601}}
NAV_HEADER_TILES = {810: 81, 975: 73}
NAV_WARNING = 1412
NAV_BUTTONS = {
    184: ('normal', 'satellite'), 185: ('pressed', 'satellite'),
    186: ('normal', 'cancel'), 187: ('pressed', 'cancel'),
    188: ('normal', 'cancel'), 189: ('pressed', 'cancel'),
    194: ('normal', 'firmware'), 195: ('pressed', 'firmware'),
    209: ('normal', 'settings'), 210: ('pressed', 'settings'),
    211: ('normal', 'system'), 212: ('pressed', 'system'),
    882: ('disabled', 'cancel'), 883: ('disabled', 'cancel'), 887: ('disabled', 'satellite'),
    889: ('disabled', 'settings'), 891: ('disabled', 'firmware'), 892: ('disabled', 'system'),
    1270: ('pressed', 'route'), 1271: ('disabled', 'route'), 1272: ('normal', 'route'),
    1273: ('pressed', 'details'), 1274: ('disabled', 'details'), 1275: ('normal', 'details'),
    1276: ('pressed', 'flag'), 1277: ('disabled', 'flag'), 1278: ('normal', 'flag'),
}
MAIN_SHOT = 45
AA_WIDTH = 344
AA_HEIGHT = 62
AA_CONTROL = 0x2438
# Verified control record offsets in the sealed NMN01 shot. The final field is
# the original event ID. The first pair of left buttons are alternative states.
MAIN_CONTROLS = {
    0xa6: ((514, 84, 247, 113, 2), (20, 99, 247, 111)),
    0x17b: ((44, 84, 247, 113, 15), (20, 224, 247, 111)),
    0xf4c: ((44, 84, 247, 113, 1), (20, 224, 247, 111)),
    0x109f: ((541, 206, 255, 114, 3), (276, 99, 247, 111)),
    0x11b3: ((4, 206, 255, 124, 4), (276, 224, 247, 111)),
    0x12c7: ((514, 334, 247, 113, 5), (532, 99, 247, 111)),
    0x20fc: ((39, 330, 255, 124, 31), (532, 224, 247, 111)),
    AA_CONTROL: ((295, 412, 210, 53, 32513), ((800 - AA_WIDTH) // 2, 369, AA_WIDTH, AA_HEIGHT)),
}
MAIN_CAPTIONS = {'1621', '1622', '1624', '1625', '1626', '1627', '5043'}
NAV_SHOTS = set(range(5, 64)) | set(range(65, 118))
AA_MENU_STATES = {2200: 'normal', 2201: 'pressed', 2202: 'disabled'}
AV_PROTECTED_SHOTS = {22, 23, 24, 25, 59, 60, 61}
AV_CAMERA_RESOURCES = {179, 653, 665, 666, 674}
CANVAS = (10, 21, 34)
AA_UI = {'/Application/NAVI/i30aa.exe': False, '/Application/NAVI/i30nav.dll': True}


def rgb565(r, g, b):
    return (r >> 3) << 11 | (g >> 2) << 5 | b >> 3


def channels(word):
    return (word >> 11) * 255 // 31, ((word >> 5) & 63) * 255 // 63, (word & 31) * 255 // 31


def palette(word):
    # These are the two unchanged compositing keys in the referenced .061 bitmaps.
    if word in (0, 0xf81f, 0xf818):
        return word
    r, g, b = channels(word)
    if b > r + 14 and b > g + 12 and r < 96:
        light = (r + 2 * g + b) // 4
        return rgb565(5 + light * 13 // 16, 9 + light * 17 // 16, 15 + light * 21 // 16)
    if g > r + 32 and b > r + 24 and abs(g - b) < 55:
        return rgb565(min(255, (r + g) // 2 + 16), max(0, g - 12), min(255, b + 7))
    return word


def silver(r, g, b):
    return 119 <= min(r, g, b) and max(r, g, b) - min(r, g, b) <= 36


def silver_button(image, w, h, stride):
    if not (55 <= w <= 255 and 35 <= h <= 86):
        return False
    samples = [image[y * stride + x] for y in (h // 5, h // 2, h * 4 // 5)
               for x in (w // 7, w * 6 // 7)]
    return all(silver(*channels(word)) for word in samples)


def silver_palette(word):
    r, g, b = channels(word)
    if silver(r, g, b):
        light = 140 + ((r + g + b) // 3 - 119) * 3 // 8
        return rgb565(light, light + 14, light + 23)
    return palette(word)


def index_layout(gcf):
    shots, shot_count, index, count, shot_start, data_start = unpack_from('<4H2I', gcf, 12)
    if (shots, index, shot_start) != (44, shots + shot_count * 20, index + count * 20):
        raise ValueError('Unexpected GCF table layout')
    shot_items = []
    for number in range(shot_count):
        start = shot_start + unpack_from('<I', gcf, shots + number * 20 + 16)[0]
        tag, length = unpack_from('<2s2xI', gcf, start)
        end = start + 8 + length
        if tag != b'ST' or start < shot_start or end > data_start:
            raise ValueError('Unexpected GCF shot record')
        shot_items.append(gcf[start:end])
    return index, count, data_start, shot_items


def bitmap_layout(gcf, start):
    length, = unpack_from('<I', gcf, start + 3)
    if gcf[start:start + 3] != b'RC\x01' or gcf[start + 11:start + 13] != b'BM':
        raise ValueError('Unexpected bitmap resource entry')
    offset = start + 11 + unpack_from('<I', gcf, start + 21)[0]
    w, h, planes, bits, fmt = unpack_from('<iiHHI', gcf, start + 29)
    entry_end = start + 7 + length
    stride = ((w * 2 + 3) & ~3) // 2
    end = offset + stride * h * 2
    if w <= 0 or h <= 0 or offset < start + 65 or entry_end - end not in (0, 2) or entry_end > len(gcf):
        raise ValueError('Unexpected RGB bitmap geometry')
    if planes != 1 or bits != 16 or fmt != 3 or unpack_from('<III', gcf, start + 65) != (0xf800, 0x7e0, 0x1f):
        return None
    return offset, end, w, h, stride


# Original line artwork. Coordinates are relative to the centre of the icon.
GLYPHS = {
    'cancel': ([(-12, 7, -3, -12), (-3, -12, 5, 3), (5, 3, -12, 7),
                (5, 3, 13, 11), (5, 11, 13, 3)], []),
    'route': ([(-11, 6, -4, -4), (-4, -4, 4, 3), (4, 3, 11, -8)],
              [(-11, 7, 3), (11, -8, 3)]),
    'details': ([(-12, -9, 10, -9), (-12, -2, 10, -2), (-12, 5, -2, 5),
                 (6, 5, 6, 11)], [(6, 0, 0.7)]),
    'settings': ([(-12, -8, 12, -8), (-12, 0, 12, 0), (-12, 8, 12, 8)],
                 [(-5, -8, 2.3), (4, 0, 2.3), (-2, 8, 2.3)]),
    'flag': ([(-9, -11, -9, 12), (-9, -11, 10, -11), (10, -11, 6, -4),
              (6, -4, 10, 3), (10, 3, -9, 3)], []),
    'system': ([(-10, -10, 10, -10), (10, -10, 10, 10), (10, 10, -10, 10),
                (-10, 10, -10, -10), (0, -1, 0, 5), (-13, -5, -10, -5),
                (-13, 5, -10, 5), (10, -5, 13, -5), (10, 5, 13, 5)], [(0, -5, 0.7)]),
    'satellite': ([(-10, -5, 3, 8), (-10, -5, -9, 4), (-9, 4, -3, 10),
                   (-3, 10, 3, 8), (-3, 10, -7, 13), (4, 1, 10, -5),
                   (5, -7, 5, -11), (11, -2, 15, -2)], [(10, -7, 2)]),
    'firmware': ([(-10, -12, 5, -12), (5, -12, 10, -7), (10, -7, 10, 12),
                  (10, 12, -10, 12), (-10, 12, -10, -12), (-5, -2, 5, -2),
                  (-5, 4, 5, 4)], []),
    'projection': ([(-11, 9, -3, -11), (-3, -11, 3, 2), (3, 2, 10, 8),
                    (10, 8, 0, 4), (0, 4, -11, 9)], []),
}


def glyph_ink(icon, x, y):
    lines, circles = GLYPHS[icon]
    distances = [stroke(x, y, line[:2], line[2:]) for line in lines]
    distances.extend(abs(hypot(x - a, y - b) - r) for a, b, r in circles)
    return max(0, min(1, 1.7 - min(distances)))


def mix(a, b, amount):
    return tuple(round(x + (y - x) * amount) for x, y in zip(a, b, strict=True))


def rounded_distance(x, y, left, top, right, bottom, radius):
    dx = max(left + radius - x, x - right + radius, 0)
    dy = max(top + radius - y, y - bottom + radius, 0)
    return hypot(dx, dy) - radius


def paint_backdrop(image, w, h, stride, number):
    if (w, h) != (800, 480):
        raise ValueError('Unexpected OEM backdrop size')
    for row in range(h):
        start = (h - row - 1) * stride
        if row < 72:
            color = (17, 33, 51)
        elif row == 72:
            color = (46, 68, 93)
        else:
            color = CANVAS
        image[start:start + w] = array('H', [rgb565(*color)]) * w
        if row == 72 and number == NAV_BACKDROP:
            image[start + 26:start + 72] = array('H', [rgb565(103, 190, 237)]) * 46


def paint_warning(image, w, h, stride):
    if (w, h) != (800, 480):
        raise ValueError('Unexpected OEM warning backdrop size')
    for y in range(h):
        for x in range(w):
            pos = (h - y - 1) * stride + x
            # The whole original warning panel (copy, red symbol and edge)
            # remains byte-identical. Only the decorative surround changes.
            if not (55 <= x <= 744 and 35 <= y <= 385):
                image[pos] = rgb565(*CANVAS)


def paint_main(image, width, height, stride, number):
    state, icon = NAV_BUTTONS[number]
    info = icon in ('satellite', 'firmware')
    if info and (width, height) != (298, 108):
        raise ValueError('Unexpected system-information button geometry')
    icon_x = {'satellite': 235, 'firmware': 55}.get(icon, 123)
    icon_y = 52 if info else 36
    right = width - 7 if info else 243
    fill, edge, mark, ink = {
        'normal': ((24, 41, 61), (41, 65, 92), (34, 58, 90), (190, 221, 255)),
        'pressed': ((36, 76, 126), (127, 189, 241), (44, 92, 147), (240, 250, 255)),
        'disabled': ((14, 27, 42), (26, 44, 63), (21, 39, 58), (118, 142, 165)),
    }[state]
    for y in range(height):
        for x in range(width):
            pos = (height - y - 1) * stride + x
            distance = rounded_distance(x, y, 3, 3, right, 97 if info else 106, 18)
            color = CANVAS
            if distance <= 0:
                color = mix(edge, fill, min(1, -distance))
                if rounded_distance(x, y, icon_x - 22, icon_y - 22, icon_x + 22, icon_y + 22, 12) <= 0:
                    color = mix(mark, ink, glyph_ink(icon, x - icon_x, y - icon_y))
            image[pos] = rgb565(*color)


def source_caption(source, stride, x, y, pressed):
    r, g, b = channels(source[(52 - y) * stride + x])
    return float(max(r, g, b) <= 56 if pressed else min(r, g, b) >= 165)


def smooth_caption(source, stride, x, y, pressed):
    left, top = int(x), int(y)
    fx, fy = x - left, y - top
    above = source_caption(source, stride, left, top, pressed) * (1 - fx)
    above += source_caption(source, stride, left + 1, top, pressed) * fx
    below = source_caption(source, stride, left, top + 1, pressed) * (1 - fx)
    below += source_caption(source, stride, left + 1, top + 1, pressed) * fx
    return above * (1 - fy) + below * fy


def paint_aa_menu(source, stride, number):
    state = AA_MENU_STATES[number]
    fill, edge, glyph = {
        'normal': ((25, 65, 114), (83, 147, 204), (237, 246, 255)),
        'pressed': ((38, 102, 157), (125, 208, 247), (237, 246, 255)),
        'disabled': ((22, 41, 63), (50, 71, 88), (132, 151, 167)),
    }[state]
    image = array('H', [TRANSPARENT]) * (AA_WIDTH * AA_HEIGHT)
    for y in range(AA_HEIGHT):
        for x in range(AA_WIDTH):
            pos = (AA_HEIGHT - 1 - y) * AA_WIDTH + x
            distance = rounded_distance(x, y, 2, 2, AA_WIDTH - 3, AA_HEIGHT - 3, 17)
            if distance > 0:
                continue
            shade = mix(edge, fill, min(1, -distance))
            if 92 <= x <= 254 and 18 <= y <= 44:
                alpha = smooth_caption(source, stride, 53 + (x - 92) * 0.87,
                                       12 + (y - 18) * 0.9, state == 'pressed')
                shade = mix(shade, glyph, alpha)
            elif rounded_distance(x, y, 36, 10, 78, 51, 11) <= 0:
                shade = mix((48, 98, 152), glyph, glyph_ink('projection', x - 57, y - 31))
            image[pos] = rgb565(*shade)
    return image


def resize_aa_resources(result, index, data_start, replacements):
    if not replacements:
        return
    first = data_start + unpack_from('<I', result, index + min(replacements) * 20 + 16)[0]
    tail = bytearray()
    cursor = first
    for number, pixels in replacements.items():
        entry = index + number * 20 + 16
        start = data_start + unpack_from('<I', result, entry)[0]
        if start != cursor:
            raise ValueError('Expected contiguous Android Auto resources at the GCF tail')
        end = start + 7 + unpack_from('<I', result, start + 3)[0]
        offset, _, _, _, _ = bitmap_layout(result, start)
        block = bytearray(result[start:offset])
        size = len(block) + len(pixels)
        pack_into('<IHH', block, 3, size - 7, AA_WIDTH, AA_HEIGHT)
        pack_into('<I', block, 13, size - 11)
        pack_into('<ii', block, 29, AA_WIDTH, AA_HEIGHT)
        pack_into('<I', block, 45, len(pixels))
        pack_into('<I', result, entry, first + len(tail) - data_start)
        tail.extend(block)
        tail.extend(pixels)
        cursor = end
    if cursor != len(result):
        raise ValueError('Unexpected data after the Android Auto resources')
    result[first:] = tail


def layout_main_menu(result, shot):
    shot_start = unpack_from('<I', result, 20)[0]
    shot_start += unpack_from('<I', result, 44 + MAIN_SHOT * 20 + 16)[0]
    for offset, (original, geometry) in MAIN_CONTROLS.items():
        if unpack_from('<5H', shot, offset + 12) != original:
            raise ValueError('Unexpected main menu control geometry or event')
        pack_into('<4H', result, shot_start + offset + 12, *geometry)
    captions = set()
    for offset in range(len(shot) - 63):
        if shot[offset:offset + 3] != b'\x09\x3c\0':
            continue
        caption = shot[offset + 52:offset + 60].decode('utf-16le', errors='replace')
        if caption not in MAIN_CAPTIONS:
            continue
        # These captions are stock resource IDs. The existing renderer and the
        # state-dependent normal/disabled colors still supply the actual text.
        # The registered-location caption is left-aligned by GDdNavi at runtime.
        # Centre its text area using the measured 128-pixel WinCE caption.
        left, right = (58, 192) if caption == '1625' else (10, 237)
        pack_into('<6I', result, shot_start + offset + 7, left, 62, right, 105, 0, 37)
        captions.add(caption)
    if captions != MAIN_CAPTIONS:
        raise ValueError(f'Unexpected main menu caption set: {sorted(captions)}')


def theme_gcf(data, path):
    if sys.byteorder != 'little':
        raise ValueError('This builder requires little-endian RGB565 arrays')
    index, count, data_start, shots = index_layout(data)
    lut = [palette(word) for word in range(65536)]
    silver_lut = [silver_palette(word) for word in range(65536)]
    result = bytearray(data)
    changed, preserved, aa_bitmaps = [], [], {}
    for number in range(count):
        entry = index + number * 20
        key = data[entry:entry + 16]
        owners = {i for i, shot in enumerate(shots) if key in shot}
        # Keep reverse overlays and their shared assets byte-for-byte.
        if path == AV and (owners & AV_PROTECTED_SHOTS or number in AV_CAMERA_RESOURCES):
            preserved.append(number)
            continue
        if path == NAV and not (owners & NAV_SHOTS or number == NAV_WARNING or number in AA_MENU_STATES):
            continue
        first = data_start + unpack_from('<I', data, entry + 16)[0]
        layout = bitmap_layout(data, first)
        if layout is None:
            continue
        start, end, width, height, stride = layout
        source = array('H')
        source.frombytes(data[start:end])
        if number in PAGE_BACKDROPS.get(path, ()):
            dest = source[:]
            paint_backdrop(dest, width, height, stride, number)
        elif path == NAV and number in NAV_HEADER_TILES:
            if (width, height) != (10, NAV_HEADER_TILES[number]):
                raise ValueError('Unexpected OEM header tile geometry')
            dest = source[:]
            header = array('H', [rgb565(17, 33, 51)]) * width
            rule = array('H', [rgb565(46, 68, 93)]) * width
            for row in range(height):
                dest[row * stride:row * stride + width] = rule if not row else header
        elif path == NAV and number == NAV_WARNING:
            dest = source[:]
            paint_warning(dest, width, height, stride)
        elif path == NAV and number in NAV_BUTTONS:
            dest = source[:]
            paint_main(dest, width, height, stride, number)
        elif path == NAV and number in AA_MENU_STATES:
            if (width, height) != (210, 53):
                raise ValueError('Unexpected Android Auto button size')
            aa_bitmaps[number] = paint_aa_menu(source, stride, number).tobytes()
            changed.append(number)
            continue
        else:
            lookup = silver_lut if silver_button(source, width, height, stride) else lut
            dest = array('H', (lookup[word] for word in source))
            if stride != width:
                for row in range(height):
                    pad = row * stride + width
                    dest[pad:pad + stride - width] = source[pad:pad + stride - width]
        if source != dest:
            result[start:end] = dest.tobytes()
            changed.append(number)
    assert result[:data_start] == data[:data_start] and len(result) == len(data)
    if path == NAV:
        layout_main_menu(result, shots[MAIN_SHOT])
        resize_aa_resources(result, index, data_start, aa_bitmaps)
    return bytes(result), {'changed_resources': changed, 'preserved_camera_resources': preserved}


def repack(header, payload, replacements, *, resize=()):
    inventory = dict(app_files(header, payload))
    rebuilt = bytearray(header)
    packed = bytearray()
    unpacked_delta = 0
    for (path, original), (_, _, _, entry, chunks) in zip(
            inventory.items(), read_members(header, payload), strict=True):
        new = replacements.get(path)
        if (new is not None and path not in AA_UI and path not in (NAV, NAVI_EXE)
                and path not in resize and len(new) != len(original)):
            raise ValueError(f'Theme must preserve installed allocation: {path}')
        if new is not None:
            unpacked_delta += len(new) - len(original)
            pack_into('<I', rebuilt, int(entry['name_offset'], 16) - 8, len(new))
        offset = 0
        for i, chunk in enumerate(chunks):
            length, prior = chunk['bytes'], int(chunk['offset'], 16)
            if new is not None and i == len(chunks) - 1:
                length = len(new) - offset
            if not 0 < length <= 32 * 1024 * 1024:
                raise ValueError('Unexpected APP chunk size')
            data = (original if new is None else new)[offset:offset + length]
            encoded = payload[prior:prior + chunk['packed_bytes']] if new is None else zlib.compress(data, 9)
            record = int(chunk['header_md5_offset'], 16)
            rebuilt[record:record + 32] = descriptor(data, len(packed), len(encoded))
            packed.extend(encoded)
            offset += length
    pack_into('<I', rebuilt, 0x110, unpack_from('<I', header, 0x110)[0] + unpacked_delta)
    pack_into('<I', rebuilt, 0x118, len(packed))
    rebuilt[0x28:0x38] = md5(rebuilt[0x38:]).digest()
    if dict(app_files(rebuilt, packed)) != inventory | replacements:
        raise ValueError('Themed archive did not round-trip')
    return bytes(rebuilt), bytes(packed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--stock-navi', type=Path, required=True, help='Original .061 GDdNavi.exe')
    parser.add_argument('--compiler', type=Path, required=True, help='ARM compiler used for the checked .061 menu hook')
    parser.add_argument('--aa-ui', type=Path, help='Use only the settings EXE and native display DLL of this CE build')
    args = parser.parse_args()
    output = validate_output_scope(args.output)
    header, payload = ((args.baseline / name).read_bytes() for name in ARCHIVE_NAMES)
    if (sha256(header).hexdigest(), sha256(payload).hexdigest()) != (FROZEN_HEADER, FROZEN_VOLUME):
        raise ValueError('Expected the sealed 10c4c38 APP baseline')
    members = dict(app_files(header, payload))
    patches, report = {}, {}
    source = args.stock_navi.read_bytes()
    compiler = args.compiler.resolve(strict=True)
    original, _ = patch_navigation(source, compiler, native_projection=True)
    if original != members[NAVI_EXE]:
        raise ValueError('Rebuilt legacy ARM hit handler differs from the sealed candidate')
    relocated, _ = patch_navigation(source, compiler, native_projection=True, menu_rect=MAIN_CONTROLS[AA_CONTROL][1])
    patches[NAVI_EXE] = bytes(relocated)
    for path in (NAV, AV, PHONE):
        patches[path], report[path] = theme_gcf(members[path], path)
    if args.aa_ui:
        for path, dll in AA_UI.items():
            patches[path] = read_ce_app(args.aa_ui / Path(path).name, dll=dll)
    pair = repack(header, payload, patches)
    output.mkdir(parents=True, exist_ok=False)
    for name, binary in zip(ARCHIVE_NAMES, pair):
        (output / name).write_bytes(binary)
    print(json.dumps({'resources': report, 'changed_paths': sorted(patches),
                      'installed_bytes_delta': sum(len(data) - len(members[path]) for path, data in patches.items()),
                      'compressed_bytes_delta': len(pair[1]) - len(payload),
                      'package_sha256': {n: sha256(b).hexdigest() for n, b in zip(ARCHIVE_NAMES, pair)}},
                     indent=2))


if __name__ == '__main__':
    main()
