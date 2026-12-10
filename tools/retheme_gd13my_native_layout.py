"""Apply the approved navy artwork and two-column layout to the .061 PC APP."""

import argparse
from array import array
from hashlib import sha256
import json
from pathlib import Path
from struct import pack_into, unpack_from

import pefile
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from retheme_gd13my_gcf import (
    AA_MENU_STATES, AA_UI, ARCHIVE_NAMES, AV, AV_CAMERA_RESOURCES, AV_PROTECTED_SHOTS,
    MAIN_CAPTIONS, MAIN_CONTROLS, MAIN_SHOT, NAV, PHONE, app_files,
    bitmap_layout, index_layout, read_ce_app, repack, validate_output_scope,
)
from retheme_gd13my_native_navy import CONSENT_DARK, CONSENT_LIGHT, SEALED, style_gcf
from retheme_gd13my_remaining_ui import (
    AV_BODY, BOOT_WARNING, DESTINATION, DESTINATION_SHOT, NAV_TABS, PHONE_BODY,
    RADIO_PRESETS, bitmap_words, decode, glyph, transparent,
)

ART = Path(__file__).with_name('nv61_art')
SYSTEM = '/Application/uComH_New.exe'
CONSENT_ORIGIN = (336, 383)
RAISED_CONSENT_ORIGIN = (336, 368)
ART_IDS = {
    # Native normal, pressed and disabled IDs for each approved menu position.
    (0, 0): ((186, 188), (187, 189), (883, 882)),
    (1, 0): ((209,), (210,), (889,)),
    (0, 1): ((1272,), (1270,), (1271,)),
    (1, 1): ((1278,), (1276,), (1277,)),
    (0, 2): ((1275,), (1273,), (1274,)),
    (1, 2): ((211,), (212,), (892,)),
}
POSITIONS = {1: (0, 0), 15: (0, 0), 2: (1, 0), 4: (0, 1), 3: (1, 1), 31: (0, 2), 5: (1, 2)}
WIDTH, HEIGHT = 352, 84
NAVY_PANEL = ((32, 55, 91), (15, 29, 53), (75, 116, 165), (111, 152, 201))


def load_art(name, size):
    with Image.open(ART / (name + '.png')) as image:
        if image.size != size:
            raise ValueError(f'Unexpected artwork dimensions: {name}')
        return image.convert('RGB')


def map_menu(result, original):
    shot = index_layout(original)[3][MAIN_SHOT]
    start = unpack_from('<I', original, 20)[0]
    start += unpack_from('<I', original, 44 + MAIN_SHOT * 20 + 16)[0]
    for offset, (reference, rect) in MAIN_CONTROLS.items():
        event = reference[-1]
        existing = unpack_from('<5H', shot, offset + 12)
        if existing != rect + (event,):
            raise ValueError(f'Unexpected native menu event: {existing}')
        if event in POSITIONS:
            col, row = POSITIONS[event]
            pack_into('<4H', result, start + offset + 12, 30 + 388 * col, 88 + 93 * row, WIDTH, HEIGHT)
    captions = set()
    for offset in range(len(shot) - 63):
        if shot[offset:offset + 3] != b'\x09\x3c\0':
            continue
        caption = shot[offset + 52:offset + 60].decode('utf-16le', errors='replace')
        if caption not in MAIN_CAPTIONS:
            continue
        # Preserve the original caption ID, style and font. The bookmark
        # controller anchors its caption at the left edge of the rectangle.
        end = {'1625': 240, '1627': 220}.get(caption, 202)
        pack_into('<4I', result, start + offset + 7, 98, 19, end, 66)
        captions.add(caption)
    if captions != MAIN_CAPTIONS:
        raise ValueError('Unexpected native main menu caption set')


def pixel_bytes(image, pitch):
    words = bitmap_words(image)
    if image.width == pitch:
        return words.tobytes()
    padded = array('H', [0]) * (pitch * image.height)
    for row in range(image.height):
        padded[row * pitch:row * pitch + image.width] = words[row * image.width:(row + 1) * image.width]
    return padded.tobytes()


def replace_bitmaps(data, replacements, *, menu=False, resize_owners=()):
    index, count, base, shots = index_layout(data)
    result = bytearray(data)
    if menu:
        map_menu(result, data)
    locations = [(base + unpack_from('<I', data, index + 20 * number + 16)[0], number)
                 for number in range(count)]
    if len(set(offset for offset, _ in locations)) != count:
        raise ValueError('Expected distinct native GCF resource slots')
    output = bytearray()
    cursor = base
    shift = 0
    for offset, number in sorted(locations):
        directory = index + 20 * number + 16
        pack_into('<I', result, directory, offset + shift - base)
        if number not in replacements:
            continue
        first, last, w, h, pitch = bitmap_layout(data, offset)
        artwork = replacements[number]
        end = offset + 7 + unpack_from('<I', data, offset + 3)[0]
        output.extend(data[cursor:offset])
        if (w, h) == artwork.size:
            original = array('H')
            original.frombytes(data[first:last])
            words = bitmap_words(artwork)
            for row in range(h):
                original[row * pitch:row * pitch + w] = words[row * w:(row + 1) * w]
            output.extend(data[offset:first] + original.tobytes() + data[last:end])
        else:
            owners = tuple(i for i, shot in enumerate(shots) if data[directory-16:directory] in shot)
            allowed = (MAIN_SHOT,) if menu else tuple(resize_owners)
            if not allowed or owners != allowed:
                raise ValueError(f'Unexpected resized bitmap ownership: {number}')
            width, height = artwork.size
            pixels = pixel_bytes(artwork, (width + 1) & ~1)
            header = bytearray(data[offset:first])
            size = len(header) + len(pixels) + end - last
            pack_into('<IHH', header, 3, size - 7, width, height)
            pack_into('<I', header, 13, size - 11)
            pack_into('<ii', header, 29, width, height)
            pack_into('<I', header, 45, len(pixels))
            output.extend(header + pixels + data[last:end])
            shift += size - (end - offset)
        cursor = end
    output.extend(data[cursor:])
    return bytes(result[:base] + output)


def panel(image, box, radius, top, bottom, rim, inset, *, diagonal=False):
    x, y, right, lower = box
    width, height = right - x, lower - y
    ramp = Image.linear_gradient('L')
    shading = ramp.resize((width, height))
    if diagonal:
        across = ramp.transpose(Image.Transpose.ROTATE_90).resize((width, height))
        shading = Image.blend(shading, across, 0.56)
    surface = ImageOps.colorize(shading, top, bottom)
    mask = Image.new('L', (width, height))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1), radius, fill=255)
    draw = ImageDraw.Draw(surface)
    draw.rounded_rectangle((0, 0, width - 1, height - 1), radius, outline=rim)
    draw.line((radius + 2, 2, width - radius - 3, 2), fill=inset)
    image.paste(surface, (x, y), mask)


def source_bitmap(data, number):
    ix, _, base, _ = index_layout(data)
    entry = base + unpack_from('<I', data, ix + 20 * number + 16)[0]
    start, end, width, height, pitch = bitmap_layout(data, entry)
    pixels = array('H')
    pixels.frombytes(data[start:end])
    return decode(pixels, width, height, pitch)


def tab_face(source, state):
    image = Image.new('RGB', source.size, transparent(source))
    w, h = image.size
    # WinCE supplies black text on these controls.
    panel(image, (1, 1, w-1, h-1), min(12, h // 5), *CONSENT_LIGHT[state], diagonal=True)
    return image


def update_buttons(data):
    ix, _, _, shots = index_layout(data)
    changes = {}
    for number, state in ((41, 0), (42, 1), (174, 3)):
        guid = data[ix + number * 20:ix + number * 20 + 16]
        if [i for i, shot in enumerate(shots) if guid in shot] != [103]:
            raise ValueError('Unexpected USB update button sharing')
        source = source_bitmap(data, number)
        if source.size != (143, 59) or source.getpixel((0, 0)) != (255, 0, 197):
            raise ValueError('Unexpected USB update button bitmap')
        changes[number] = tab_face(source, state)
    return changes


def search_dropdowns(data):
    changes = {}
    # The six native variants alternate down/up for each visual state.
    for first, state, ink in ((2057, 2, (70, 93, 119)),
                              (2059, 0, (15, 33, 53)),
                              (2061, 1, (12, 39, 65))):
        for number, direction in ((first, 'down'), (first + 1, 'up')):
            source = source_bitmap(data, number)
            if source.size != (79, 57) or source.getpixel((0, 0)) != (255, 0, 197):
                raise ValueError('Unexpected search dropdown bitmap')
            face = tab_face(source, state)
            glyph(ImageDraw.Draw(face), direction, 39, 28, ink, weight=4)
            changes[number] = face
    return changes


def preset_face(source, left):
    step = source.width // 4
    h = source.height
    image = Image.new('RGB', source.size, transparent(source))
    for state in range(4):
        x = state * step
        panel(image, (x+10, 15, x+step-11, h-16), 35, *CONSENT_DARK[state], diagonal=True)
        cx = x + (step - 56 if left else 56)
        panel(image, (cx-25, h//2-25, cx+25, h//2+25), 23,
              (65, 108, 151), (26, 53, 86), (99, 150, 201), (139, 178, 222))
    return image


def menu_body(source, surface, kind):
    if source.size != (800, 327):
        raise ValueError(f'Unexpected media body size: {source.size}')
    body = surface.crop((0, 80, 800, 407))
    if kind == 'media':
        panel(body, (230, 74, 570, 300), 15, *NAVY_PANEL)
        glyph(ImageDraw.Draw(body), 'media', 400, 114, (103, 163, 213))
    elif kind == 'phone':
        panel(body, (25, 16, 775, 311), 14, *NAVY_PANEL)
    elif kind == 'list':
        panel(body, (17, 10, 783, 315), 10, *NAVY_PANEL)
    return body


def sound_body(source, surface, right_panel):
    if source.size != (800, 400):
        raise ValueError('Unexpected sound setup backdrop size')
    body = surface.crop((0, 80, 800, 480))
    panel(body, (16, 16, 373, 311), 14, *NAVY_PANEL)
    panel(body, (right_panel, 16, 792, 311), 14, *NAVY_PANEL)
    # Keep the native seating art and calibration marks inside the stock
    # coordinates. Fade their original matte beyond the marks.
    seat = (69, 28, 343, 300)
    mask = Image.new('L', (seat[2] - seat[0], seat[3] - seat[1]))
    ImageDraw.Draw(mask).rounded_rectangle((14, 12, mask.width - 15, mask.height - 13), 18, fill=255)
    body.paste(source.crop(seat), seat[:2], mask.filter(ImageFilter.GaussianBlur(5)))
    return body


def volume_popup(source):
    width, height = 179, 69
    if source.size != (5 * width, height) or source.getpixel((0, 0)) != (255, 0, 197):
        raise ValueError('Unexpected shared volume popup strip')
    strip = Image.new('RGB', source.size, transparent(source))
    for state in range(5):
        x = state * width
        frame = Image.new('RGB', (width, height), transparent(source))
        panel(frame, (1, 1, width - 1, height - 1), 10, *CONSENT_DARK[0], diagonal=True)
        # Retain each native caption and the red mute symbol. The guest
        # composites the current level separately on the right.
        bounds = (11, 10, 165 if state == 4 else 120, 59)
        label = source.crop((x + bounds[0], bounds[1], x + bounds[2], bounds[3]))
        red, green, blue = label.split()
        mark = ImageChops.lighter(red, ImageChops.lighter(green, blue))
        frame.paste(label, bounds[:2], mark.point(lambda v: min(255, max(0, v - 50) * 10)))
        strip.paste(frame, (x, 0))
    return strip


def sound_arrow(source, direction, size):
    if source.size != size:
        raise ValueError(f'Unexpected sound arrow strip: {source.size}')
    width, height = source.width // 3, source.height
    strip = Image.new('RGB', source.size)
    draw = ImageDraw.Draw(strip)
    for state, ink in enumerate(((16, 36, 57), (10, 42, 69), (70, 93, 119))):
        top, bottom = CONSENT_LIGHT[state][:2]
        x = state * width
        # These sprites are blitted opaquely onto the center of the button.
        for row in range(height):
            fill = tuple(a + (b - a) * (height - 1 + 2 * row) // (4 * (height - 1))
                         for a, b in zip(top, bottom, strict=True))
            draw.line((x, row, x + width - 1, row), fill=fill)
        glyph(draw, direction, x + width // 2, height // 2, ink, weight=3)
    return strip


def dmb_search_faces(data, surface):
    empty = source_bitmap(data, 520)
    scan = source_bitmap(data, 521)
    if empty.size != (800, 327) or scan.size != empty.size:
        raise ValueError('Unexpected original DMB scan backdrops')
    select = surface.crop((0, 80, 800, 407))
    panel(select, (12, 16, 787, 311), 14, *NAVY_PANEL)

    progress = select.copy()
    panel(progress, (122, 133, 679, 207), 9,
          (21, 39, 61), (10, 22, 39), (58, 90, 126), (82, 118, 155))
    # The tuning title and channel-deletion warning are baked into the
    # original scan state. Subtract the matching background for their masks.
    for bounds in ((40, 38, 268, 100), (135, 218, 681, 264)):
        label = scan.crop(bounds)
        red, green, blue = ImageChops.difference(label, empty.crop(bounds)).split()
        mask = ImageChops.lighter(red, ImageChops.lighter(green, blue))
        progress.paste(label, bounds[:2], mask.point(lambda v: min(255, max(0, v - 2) * 5)))

    listing = source_bitmap(data, 523)
    if listing.size != (427, 236):
        raise ValueError('Unexpected DMB channel-list backdrop')
    listing = Image.new('RGB', listing.size, (11, 24, 40))
    panel(listing, (0, 0, 427, 236), 10, *NAVY_PANEL)
    draw = ImageDraw.Draw(listing)
    for row in (52, 97, 142, 187):
        draw.line((11, row, 415, row), fill=(62, 92, 128))
    return {520: select, 521: progress, 523: listing}


def audio_surfaces(data, surface):
    ix, _, _, shots = index_layout(data)
    changes = {}
    ids = dict(RADIO_PRESETS) | {i: i < 46 for i in range(41, 52, 2)}
    sound_panels = {545: 407, 654: 383}
    sound_arrows = {7: ('left', (57, 29)), 8: ('down', (87, 20)),
                    9: ('right', (57, 29)), 10: ('up', (87, 20)),
                    16: ('left', (60, 28)), 17: ('right', (60, 28))}
    search_faces = dmb_search_faces(data, surface)
    for number in {28, 170, *AV_BODY, *ids, *sound_panels, *sound_arrows, *search_faces}:
        guid = data[ix + number * 20:ix + number * 20 + 16]
        if number in AV_CAMERA_RESOURCES or any(guid in shots[i] for i in AV_PROTECTED_SHOTS):
            raise ValueError(f'Unexpected AV/camera sharing: {number}')
        if number in search_faces:
            changes[number] = search_faces[number]
            continue
        source = source_bitmap(data, number)
        if number in ids:
            output = preset_face(source, ids[number])
        elif number == 24:
            output = surface.crop((0, 80, 800, 407))
            panel(output, (30, 88, 770, 303), 17, (29, 47, 78), (13, 25, 46), (68, 103, 149), (97, 139, 181))
            draw = ImageDraw.Draw(output)
            c = 400
            draw.ellipse((c-5, 185, c+5, 195), outline=(127, 183, 229), width=2)
            draw.line((c, 196, c-15, 231, c+15, 231, c, 196), fill=(127, 183, 229), width=2)
            draw.arc((c-24, 168, c+24, 212), 127, 233, fill=(95, 160, 218), width=3)
            draw.arc((c-24, 168, c+24, 212), -53, 53, fill=(95, 160, 218), width=3)
        elif number == 28:
            output = surface.crop((290, 80, 510, 407))
            panel(output, (4, 6, 216, 317), 16, (26, 43, 73), (8, 19, 36), (68, 103, 149), (96, 136, 184))
        elif number in sound_panels:
            output = sound_body(source, surface, sound_panels[number])
        elif number in sound_arrows:
            output = sound_arrow(source, *sound_arrows[number])
        elif number == 170:
            output = volume_popup(source)
        else:
            output = menu_body(source, surface, AV_BODY[number])
        changes[number] = output
    return changes


def destination_tiles(data, surface):
    ix, _, _, shots = index_layout(data)
    changes = {}
    for offset, native, (x, y), states, icon in DESTINATION:
        bounds = (x, y, 220, 90, native[-1])
        if unpack_from('<hhHHI', shots[DESTINATION_SHOT], offset + 12) != bounds:
            raise ValueError('Unexpected destination button placement')
        for state, number in enumerate(states):
            guid = data[ix + 20 * number:ix + 20 * number + 16]
            if [i for i, shot in enumerate(shots) if guid in shot] != [DESTINATION_SHOT, 29]:
                raise ValueError('Unexpected destination tile sharing')
            source = source_bitmap(data, number)
            if source.getpixel((0, 0)) != (8, 20, 32):
                raise ValueError('Unexpected destination tile backdrop')
            # The foreground and backdrop are separate LCD planes here.
            # A keyed corner can expose map pixels, so composite the face
            # over its destination-menu background before encoding.
            image = surface.crop((x, y, x + source.width, y + source.height))
            face, badge, ink = (
                (CONSENT_DARK[0], ((69, 125, 173), (25, 54, 85), (100, 153, 198), (138, 181, 218)),
                 (234, 246, 255)),
                (CONSENT_LIGHT[1],
                 ((192, 235, 255), (115, 181, 225), (161, 218, 247), (222, 249, 255)),
                 (16, 42, 64)),
                (CONSENT_DARK[2],
                 ((48, 76, 106), (24, 44, 69), (61, 95, 131), (86, 119, 154)),
                 (135, 163, 193)),
            )[state]
            panel(image, (1, 1, 219, 89), 15, *face, diagonal=True)
            panel(image, (13, 22, 56, 68), 10, *badge, diagonal=True)
            glyph(ImageDraw.Draw(image), icon, 34, 45, ink)
            changes[number] = image
    return changes


def navigation_surfaces(surface):
    # Match the existing split lists and route overlays. Keep map and text
    # rectangles fixed so native drawing and touch routing still agree.
    layouts = {
        1393: ((8, 88, 395, 474), (403, 88, 793, 474)),
        1445: (),
        2042: ((23, 98, 777, 399),),
        2043: ((8, 88, 406, 474),),
        2044: ((142, 89, 191, 470), *((197, y, 612, y + 58) for y in (90, 219, 348))),
    }
    changes = {}
    for number, boxes in layouts.items():
        image = surface.copy()
        for box in boxes:
            panel(image, box, 8, *NAVY_PANEL)
        if number == 2042:
            draw = ImageDraw.Draw(image)
            for y in (142, 186, 230, 274):
                draw.line((24, y, 775, y), fill=(67, 96, 133))
            draw.line((262, 99, 262, 273), fill=(67, 96, 133))
        changes[number] = image
    return changes


def system_tiles(data, surface):
    ix, _, _, shots = index_layout(data)
    shot_number = 46
    shot = shots[shot_number]
    changes = {}
    for states, offset, rect in (
        ((184, 185, 887), 0xd30, (46, 216, 298, 108, 2)),
        ((194, 195, 891), 0xc5b, (455, 216, 298, 108, 3)),
    ):
        if unpack_from('<5H', shot, offset) != rect:
            raise ValueError('Unexpected system information tile placement')
        x, y, width, height, _ = rect
        for number in states:
            guid = data[ix + 20 * number:ix + 20 * number + 16]
            if [i for i, owner in enumerate(shots) if guid in owner] != [shot_number]:
                raise ValueError('Unexpected system information tile sharing')
            face = source_bitmap(data, number)
            if face.size != (width, height) or face.getpixel((0, 0)) != (8, 20, 32):
                raise ValueError('Unexpected system information tile backdrop')
            # This shot blits the complete bitmap. Replace only the edge
            # pixels of the opaque outer matte with the matching screen pixels.
            rgb = face.tobytes()
            matte = bytes((8, 20, 32))
            mask = Image.frombytes('L', face.size, bytes(
                rgb[i:i + 3] == matte for i in range(0, len(rgb), 3)))
            for edge in ((0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1)):
                ImageDraw.floodfill(mask, edge, 255)
            face.paste(surface.crop((x, y, x + width, y + height)), mask=mask.point(
                lambda value: 255 if value == 255 else 0))
            changes[number] = face
    return changes


def system_button_pixels(data, atlas):
    if sha256(data).hexdigest() != 'be9fbee622233b65a6f6c5775cee98fa93017ccf115ab53beb181a2ca6b3c029':
        raise ValueError('Unexpected .061 system manager control resources')
    pe = pefile.PE(data=data)
    result = bytearray(data)
    # This .061 branch creates the 129x53 child control using DIBs 101/102.
    # Change only its y argument so the visible button and hit area move together.
    position = pe.get_offset_from_rva(0x1528)
    if unpack_from('<I', data, position)[0] != 0xe3833095:
        raise ValueError('Unexpected .061 consent positioning instruction')
    pack_into('<I', result, position, 0xe3833000 | (CONSENT_ORIGIN[1] - 0x100))
    directory = next(r for r in pe.DIRECTORY_ENTRY_RESOURCE.entries if r.id == 2)
    for resource, height, frame in ((101, 53, 0), (102, 51, 1)):
        slot = next(v for v in directory.directory.entries if v.id == resource)
        if len(slot.directory.entries) != 1:
            raise ValueError('Unexpected localized boot-button variants')
        info = slot.directory.entries[0].data.struct
        offset = pe.get_offset_from_rva(info.OffsetToData)
        if unpack_from('<IiiHHI', data, offset) != (40, 129, height, 1, 24, 0):
            raise ValueError('Unexpected .061 boot-button DIB header')
        row_bytes = (129 * 3 + 3) & ~3
        if info.Size != 40 + row_bytes * height:
            raise ValueError('Unexpected .061 boot-button DIB extent')
        y = 480 + 53 * frame
        art = atlas.crop((0, y, 129, y+height)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        rgb = art.tobytes('raw', 'BGR')
        for row in range(height):
            start = offset + 40 + row * row_bytes
            result[start:start + 129*3] = rgb[row*129*3:(row+1)*129*3]
    return bytes(result)


def lift_native_consent(system, background, atlas):
    """Move the existing warning control and its disabled artwork together."""
    pe = pefile.PE(data=system)
    position = pe.get_offset_from_rva(0x1528)
    previous_y = CONSENT_ORIGIN[1]
    instruction = 0xe3833000 | (previous_y - 0x100)
    if unpack_from('<I', system, position)[0] != instruction:
        raise ValueError('Expected the centered .061 consent child control')
    warning = atlas.crop((0, 0, 800, 480))
    disabled = atlas.crop((0, 586, 129, 639))
    original = warning.copy()
    original.paste(disabled, CONSENT_ORIGIN)
    if (len(background) != 70 + 800 * 480 * 2 or
            unpack_from('<iiHHI', background, 18) != (800, 480, 1, 16, 3) or
            background[70:] != bitmap_words(original).tobytes()):
        raise ValueError('Expected the approved .061 warning artwork')
    warning.paste(disabled, RAISED_CONSENT_ORIGIN)
    moved = bytearray(system)
    pack_into('<I', moved, position, 0xe3833000 | (RAISED_CONSENT_ORIGIN[1] - 0x100))
    return bytes(moved), background[:70] + bitmap_words(warning).tobytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--aa-ui', type=Path, help='Include the rebuilt settings EXE and native window DLL')
    args = parser.parse_args()
    target = validate_output_scope(args.output)
    hdr, volume = ((args.baseline / name).read_bytes() for name in ARCHIVE_NAMES)
    if (sha256(hdr).hexdigest(), sha256(volume).hexdigest()) != SEALED:
        raise ValueError('Expected the sealed 797c6b0 APP')
    members = dict(app_files(hdr, volume))
    menu = load_art('menu', (704, 996))
    boot = load_art('boot', (800, 639))
    surface = load_art('surface', (800, 480))
    changes = {path: style_gcf(members[path], path, consent_faces=True)[0]
               for path in (NAV, AV, PHONE)}
    nav = ({973: surface, 974: surface} | system_tiles(changes[NAV], surface)
           | destination_tiles(changes[NAV], surface) | navigation_surfaces(surface)
           | search_dropdowns(changes[NAV]) | update_buttons(changes[NAV]))
    for (col, row), states in ART_IDS.items():
        for kind, numbers in enumerate(states):
            x, y = col * WIDTH, kind * 270 + row * 90
            for number in numbers:
                nav[number] = menu.crop((x, y, x+WIDTH, y+HEIGHT))
    for k, number in enumerate(AA_MENU_STATES):
        y = 810 + k * 62
        nav[number] = menu.crop((0, y, 344, y+62))
    for number, state in NAV_TABS.items():
        nav[number] = tab_face(source_bitmap(changes[NAV], number), state)
    changes[NAV] = replace_bitmaps(changes[NAV], nav, menu=True)
    changes[AV] = replace_bitmaps(changes[AV], audio_surfaces(changes[AV], surface))
    phone = {number: menu_body(source_bitmap(changes[PHONE], number), surface, kind)
             for number, kind in PHONE_BODY.items()}
    phone[252] = volume_popup(source_bitmap(changes[PHONE], 252))
    changes[PHONE] = replace_bitmaps(changes[PHONE], phone)
    changes[SYSTEM] = system_button_pixels(members[SYSTEM], boot)
    # The not-yet-enabled frame is baked into the startup background at the
    # same native button origin. Ready and pressed states come from SysMag.
    warning = boot.crop((0, 0, 800, 480))
    warning.paste(boot.crop((0, 586, 129, 639)), CONSENT_ORIGIN)
    old_boot = members[BOOT_WARNING]
    if len(old_boot) != 70 + 800 * 480 * 2 or unpack_from('<iiHHI', old_boot, 18) != (800, 480, 1, 16, 3):
        raise ValueError('Unexpected boot BMP container')
    changes[BOOT_WARNING] = old_boot[:70] + bitmap_words(warning).tobytes()
    if args.aa_ui:
        for path, dll in AA_UI.items():
            changes[path] = read_ce_app(args.aa_ui / Path(path).name, dll=dll)
    pair = repack(hdr, volume, changes)
    target.mkdir(parents=True, exist_ok=False)
    for name, content in zip(ARCHIVE_NAMES, pair, strict=True):
        (target / name).write_bytes(content)
    print(json.dumps({
        'installed_bytes_delta': sum(len(data) - len(members[path]) for path, data in changes.items()),
        'compressed_bytes_delta': len(pair[1]) - len(volume),
        'members': list(changes),
        'package_sha256': {name: sha256(blob).hexdigest() for name, blob in zip(ARCHIVE_NAMES, pair, strict=True)},
    }, indent=2))


if __name__ == '__main__':
    main()
