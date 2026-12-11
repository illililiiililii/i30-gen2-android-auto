"""Build the .061 settings redesign from the sealed Home qualification APP."""

from argparse import ArgumentParser
from hashlib import sha256
from os import fsync
from pathlib import Path
from struct import iter_unpack, pack, pack_into, unpack_from

from PIL import Image, ImageDraw, ImageOps

from probe_gd13my_native_layout import SIZE as MENU_SIZE, SLOTS, SEALED as HOME_SOURCE_SHA
from reflow_gd13my_native_pages import HEIGHT, POSITIONS as DESTINATION_SLOTS, WIDTH
from refine_gd13my_hmi_faces import DESTINATION_NAMES, MAIN, feature
from refine_gd13my_native_icons import HUD, clear
from retheme_gd13my_gcf import ARCHIVE_NAMES, AV, NAV, NAVI_EXE, PHONE, app_files, index_layout, repack, validate_output_scope
from retheme_gd13my_native_layout import ART_IDS, DESTINATION, POSITIONS, panel, replace_bitmaps, source_bitmap


SEALED = (
    '7e82f5991f9e63d9f3d4b5792fd06fdf5ce191d823f904059ec158f963fd8955',
    'ba7459b22f59d64c0167ffa8912cca2869029611b998964d9e648fdd36d00ce8',
)
ACCENT = '#6ba2d4'
EDGE = '#365775'
PAGE = '#0c1726'
SURFACE = '#13243a'
SETTINGS = {
    50: ((0x1baa, 148), (0x1c7f, 149), (0x1d54, 150), (0x26fb, 163), (0x42c0, 153)),
    51: ((0x8d6, 39), (0x9ab, 40), (0xa80, 41), (0x150c, 54), (0xcc0, 44)),
    52: ((0x1111, 71), (0x11e6, 72), (0xb2, 73), (0x1f4e, 88), (0x154b, 74)),
    91: ((0x429, 3), (0x4fe, 4), (0x5d3, 5), (0x8e8, 9), (0x813, 8)),
}
LOCALE = '/Application/NAVI/lcCode_Korean_lit.lcs'
CLOCK_LABELS = ((7216, '시계 버튼 기능'), (7217, '시계'))


def isolated_art(data, artwork, *bindings):
    """Clone a bitmap and redirect only the specified native shot records."""
    index, count, base, shots = index_layout(data)
    shot_start, = unpack_from('<I', data, 20)
    number, owners = bindings[0]
    directory = index + 20 * number
    original = data[directory:directory + 16]
    if len(bindings) == 1 and tuple(i for i, shot in enumerate(shots) if original in shot) == owners:
        return replace_bitmaps(data, {number: artwork})
    guid = sha256(b'GD13MY .061 settings artwork' + original + pack('<H', count)).digest()[:16]
    if guid in data[index:shot_start]:
        raise ValueError(f'Unrecognized settings bitmap binding {number}')
    offset = base + unpack_from('<I', data, directory + 16)[0]
    size = 7 + unpack_from('<I', data, offset + 3)[0]
    shot_data = bytearray(data[shot_start:base])
    for number, owners in bindings:
        directory = index + 20 * number
        original = data[directory:directory + 16]
        for i in owners:
            relative, = unpack_from('<I', data, 60 + i * 20)
            end = relative + len(shots[i])
            if original not in shots[i]:
                raise ValueError(f'Unrecognized settings bitmap binding {number}')
            shot_data[relative:end] = shot_data[relative:end].replace(original, guid)
    prefix = bytearray(data[:shot_start])
    pack_into('<HII', prefix, 18, count + 1, shot_start + 20, base + 20)
    duplicate = (bytes(prefix) + guid + pack('<I', len(data) - base) + shot_data +
                 data[base:] + data[offset:offset + size])
    return replace_bitmaps(duplicate, {count: artwork})


def move_control(result, start, shot, offset, original, target):
    if unpack_from('<5H', shot, offset) != original:
        raise ValueError(f'Unexpected settings control at {offset:#x}')
    pack_into('<4H', result, start + offset, *target)


def other_clock_controls(data):
    _, _, base, shots = index_layout(data)
    page = 91
    shot = shots[page]
    count, size = unpack_from('<HI', shot, 2)
    if (count, size, len(shot)) != (29, 6415, 6423):
        raise ValueError('Expected the sealed native Other settings record')
    # Copy the last scrolling row and retain its native background and checkbox children.
    controls = bytearray()
    for start, end, original, item, old_text, (key, _) in (
            (0x17ac,0x1881,(146,1028,353,60,30),32,'6538',CLOCK_LABELS[0]),
            (0x1691,0x17ac,(518,1030,154,57,29),33,'6537',CLOCK_LABELS[1])):
        control = bytearray(shot[start:end])
        if unpack_from('<5H', control,12) != original:
            raise ValueError('Unexpected final stock settings row')
        pack_into('<H',control,14,original[1]+64)
        pack_into('<I',control,20,item)
        previous = old_text.encode('utf-16le')
        if control.count(previous) != 1:
            raise ValueError('Unexpected settings row caption')
        controls.extend(control.replace(previous,str(key).encode('utf-16le')))
    prefix = bytearray(data[:base])
    start = unpack_from('<I', data, 20)[0]
    record = start + unpack_from('<I', data, 60 + page*20)[0]
    pack_into('<HI', prefix, record+2, count+2, size+len(controls))
    pack_into('<I', prefix, 24, base+len(controls))
    for i in range(len(shots)):
        offset = 60+i*20
        address, = unpack_from('<I',data,offset)
        if start+address > record:
            pack_into('<I',prefix,offset,address+len(controls))
    end = record+len(shot)
    out = bytes(prefix[:end] + controls + prefix[end:]) + data[base:]
    after = index_layout(out)[3]
    if after[page] != bytes(prefix[record:end] + controls) or shots[:page] != after[:page] or shots[page+1:] != after[page+1:]:
        raise ValueError('Unexpected modification outside the Other settings shot')
    return out


def clock_locale(data):
    table_end, = unpack_from('<I', data, 4)
    count, = unpack_from('<I',data,16)
    if data[:2] != b'LC' or table_end != 20+6*count:
        raise ValueError('Unexpected Korean locale directory')
    entries = dict((key,(start,size)) for key,start,size in iter_unpack('<HHH',data[20:table_end]))
    for key, text in ((6537,'적용'), (6538,'현위치 하단메뉴 자동닫힘')):
        start,size = entries[key]
        if data[table_end+start:table_end+start+size] != text.encode('utf-16le'):
            raise ValueError('Unexpected factory Other locale entries')
    prefix = bytearray(data[:table_end])
    payload = bytearray(data[table_end:])
    for key, text in CLOCK_LABELS:
        if key in entries or len(payload) >= 65536:
            raise ValueError('Locale address conflict')
        encoded = text.encode('utf-16le')
        prefix.extend(pack('<HHH',key,len(payload),len(encoded)))
        payload.extend(encoded)
    pack_into('<I',prefix,4,len(prefix))
    pack_into('<I',prefix,16,count+len(CLOCK_LABELS))
    return bytes(prefix+payload)


def button_face(source, state, *, arrow=None):
    width, height = source.size
    image = Image.new('RGB', source.size, source.getpixel((0, 0)))
    colors = (
        ('#fafcff', '#e4edf6', '#a2b8cc', '#ffffff'),
        ('#ceddec', '#b9cce0', '#789aba', '#e5eff9'),
        ('#aab8c7', '#94a3b3', '#647c93', '#c1ccd8'),
        ('#d9efff', '#bedbef', '#6da6d7', '#f4faff'),
    )[state]
    panel(image, (0, 0, width, height), 9, *colors)
    draw = ImageDraw.Draw(image)
    if state == 3:
        line = min(52, width - 20)
        draw.rounded_rectangle(((width - line) // 2, height - 6, (width + line) // 2, height - 4),
                               1, fill='#4c87b6')
    if arrow:
        x, y = width // 2, height // 2
        direction, doubled = arrow
        for shift in ((-4, 4) if doubled else (0,)):
            y_offset = y + shift
            draw.line(((x - 9, y_offset - 4 * direction), (x, y_offset + 5 * direction),
                       (x + 9, y_offset - 4 * direction)), fill='#274a68' if state != 2 else '#526981', width=3,
                      joint='curve')
    return image


def nav_setting_art(data):
    result = {}
    for number, state in ((1398, 3), (1399, 0), (1400, 1), (1219, 3), (1220, 0), (1221, 1)):
        result[number] = button_face(source_bitmap(data, number), state)
    for state, number in enumerate((2197, 2198, 2199)):
        source = source_bitmap(data, number)
        image = button_face(source, 0 if state == 0 else 1)
        # The ROM button does not have a separate caption control. Carry over its ink only.
        lane = (4, 15, source.width-4, source.height-14)
        ink = ImageOps.grayscale(source.crop(lane)).point(lambda p: max(0, min(255, (90-p)*4)))
        image.paste((21, 49, 73), lane, ink)
        result[number] = image
    for base, direction, doubled in ((45, 1, False), (51, 1, True), (57, -1, True), (63, -1, False)):
        for state in range(3):
            number = base + 2 * state
            result[number] = button_face(source_bitmap(data, number), state, arrow=(direction, doubled))
    for number in (1401, 1413, 1414, 1421, 1424, 1432, 1433):
        source = source_bitmap(data, number)
        # Original GCF captions are rendered separately. Extend the larger surface across related rows.
        image = Image.new('RGB', source.size, source.getpixel((0, 0)))
        width, height = image.size
        draw = ImageDraw.Draw(image)
        heading = number in (1401, 1413)
        draw.rounded_rectangle((0, 0, width-1, height-1), 7, fill='#1a314a' if heading else SURFACE)
        draw.line((7, height-2, width-8, height-2), fill='#314d68')
        if heading:
            draw.rounded_rectangle((3, 10, 5, height-12), 1, fill=ACCENT)
        result[number] = image
    for number in (584, 590):
        source = source_bitmap(data, number)
        mark = Image.new('RGB', source.size, source.getpixel((0, 0)))
        width, height = mark.size
        draw = ImageDraw.Draw(mark)
        checked = number == 590
        draw.rounded_rectangle((3, 2, width-4, height-3), 5,
                               fill='#3774a7' if checked else '#152f47', outline=ACCENT, width=2)
        if checked:
            draw.line(((9, 15), (14, 20), (23, 10)), fill='#f5fbff', width=3)
        result[number] = mark
    track = source_bitmap(data, 823)
    track = Image.new('RGB', track.size, track.getpixel((0, 0)))
    ImageDraw.Draw(track).rounded_rectangle((5, 1, 11, track.height-2), 3, fill='#284258')
    result[823] = track
    thumb = source_bitmap(data, 87)
    thumb = Image.new('RGB', thumb.size, thumb.getpixel((0, 0)))
    ImageDraw.Draw(thumb).rounded_rectangle((0, 1, 6, thumb.height-2), 3, fill='#80acca')
    result[87] = thumb
    return result


def software_information(backdrop):
    image = backdrop.copy()
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((23, 98, 776, 275), 11, fill='#12273a', outline=EDGE)
    draw.rectangle((262, 99, 774, 273), fill=SURFACE)
    draw.line((261, 99, 261, 273), fill=EDGE)
    for y in (142, 186, 230):
        draw.line((38, y, 762, y), fill='#2b455d')
    draw.rounded_rectangle((23, 288, 776, 397), 11, fill='#0f2032', outline='#29445e')
    return image


def gps_information(source, backdrop):
    image = backdrop.copy()
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((34, 97, 767, 458), 13, fill=SURFACE, outline=EDGE)
    draw.line((420, 116, 420, 436), fill=EDGE)
    # The stock satellite markers are drawn over this fixed globe at runtime.
    globe = (64, 108, 392, 453)
    globe_mask = Image.new('L', (globe[2] - globe[0], globe[3] - globe[1]))
    ImageDraw.Draw(globe_mask).ellipse((8, 8, 317, 336), fill=255)
    image.paste(source.crop(globe), globe[:2], globe_mask)
    for name, box in (((500, 173, 552, 208), (469, 212, 723, 257)),
                      ((500, 261, 552, 296), (469, 298, 723, 428))):
        ink = ImageOps.grayscale(source.crop(name)).point(lambda p: max(0, min(255, (p-90)*3)))
        image.paste((236, 245, 255), name, ink)
        draw.rounded_rectangle((475, name[1] + 11, 480, name[1] + 19), 2, fill=ACCENT)
        draw.rounded_rectangle(box, 7, fill='#0e1c2c', outline=EDGE)
    return image


def refresh_native_icons(data, matte):
    replacements = {}
    for event, (x, y) in SLOTS.items():
        width, height = MENU_SIZE
        grid = POSITIONS[event]
        for state, ids in enumerate(ART_IDS[grid]):
            art = feature(matte.crop((x, y, x+width, y+height)), (0, 0, width, height), 18,
                          MAIN[grid], (width//2, 36), 43, state, light_press=True, raster=True)
            replacements.update(dict.fromkeys(ids, art))
    for (x, y), (_, _, _, ids, symbol) in zip(DESTINATION_SLOTS, DESTINATION, strict=True):
        for state, number in enumerate(ids):
            art = matte.crop((x, y, x+WIDTH, y+HEIGHT))
            replacements[number] = feature(art, (0, 0, WIDTH, HEIGHT), 16,
                                           DESTINATION_NAMES.get(symbol, symbol), (40, HEIGHT//2), 36,
                                           state, light_press=True, raster=True)
    return replace_bitmaps(data, replacements)


def destination_rail(data):
    """Align the existing home, office and four saved-place controls."""
    from gd13my_raster_icons import rendered_icon

    _, _, _, shots = index_layout(data)
    result = bytearray(data)
    pages = (
        (9, (0x1dc5, 0x2297, 0x25cb, 0x2700, 0x2835, 0x296a), (6, 11, 30, 31, 32, 33)),
        (29, (0x2495, 0x254e, 0x2607, 0x273e, 0x2875, 0x29ac), (60, 61, 62, 63, 64, 65)),
    )
    for page, offsets, events in pages:
        start = unpack_from('<I', data, 20)[0] + unpack_from('<I', data, 60 + page * 20)[0]
        shot = shots[page]
        for i, (at, event) in enumerate(zip(offsets, events, strict=True)):
            width = 80 if i < 2 else 150
            old_x = (11, 95, 179, 333, 487, 641)[i]
            move_control(result, start, shot, at, (old_x, 409, width, 61, event),
                         (15 + i * 130, 409, 120, 61))
            bounds = (((10, 7, 60, 48), (30, 7, 60, 48)),) if i < 2 else (
                ((5, 0, 145, 61), (5, 0, 116, 61)),
                ((67, 0, 145, 61), (56, 0, 118, 61)),
            )
            for old, new in bounds:
                encoded = pack('<4I', *old)
                area = shot[at:at+265] if i >= 2 else shot[at:at+140]
                if area.count(encoded) != 1:
                    raise ValueError(f'Unexpected saved-place child geometry on page {page}, event {event}')
                pack_into('<4I', result, start+at+area.index(encoded), *new)

    art = {}
    key = (255, 0, 197)
    for number, state in ((1263, 0), (1264, 1), (1265, 2), (1266, 0), (1267, 1)):
        source = source_bitmap(data, number)
        expected = (80 if number < 1266 else 150, 61)
        if source.size != expected or source.getpixel((0, 0)) != key:
            raise ValueError(f'Unexpected saved-place button artwork {number}')
        art[number] = button_face(Image.new('RGB', (120, 61), key), state)
    # The runtime substitutes 2138–2140 for places that have yet to be registered.
    for number, name, unregistered in (
            (1268, 'home', False), (1269, 'buildings', False), (2078, 'flag', False),
            (2140, 'home', True), (2139, 'buildings', True), (2138, 'flag', True)):
        source = source_bitmap(data, number)
        if source.size != (60, 48) or source.getpixel((0, 0)) != key:
            raise ValueError(f'Unexpected saved-place icon geometry {number}')
        special = name == 'flag'
        glyph = rendered_icon(name, 28 if special else 34, dark=True)
        icon = Image.new('RGB', source.size, key)
        icon.paste(glyph.convert('RGB'), (7, 9) if special else (12, 5),
                   glyph.getchannel('A').point(lambda a: 255 if a >= 128 else 0))
        if unregistered:
            draw = ImageDraw.Draw(icon)
            x = 33 if special else 43
            draw.ellipse((x-8,25,x+8,41), fill='#d9edff', outline='#5687ae')
            draw.line((x-4,33,x+4,33), fill='#274a68', width=2)
            draw.line((x,29,x,37), fill='#274a68', width=2)
        art[number] = icon
    return replace_bitmaps(bytes(result), art, resize_owners=(9, 29))


def refresh_map_icons(data):
    from gd13my_raster_icons import paste_icon

    replacements = {}
    for number, (symbol, disabled, warning) in HUD.items():
        if warning:
            continue
        art = source_bitmap(data,number)
        if art.size != (107,60):
            raise ValueError(f'Unexpected map operation bitmap {number}')
        left = 59 if symbol == 'volume' else 65
        clear(art,(left,9,103,51))
        paste_icon(art,symbol,(84,29),34,muted=disabled)
        replacements[number] = art
    return replace_bitmaps(data,replacements)


def safety_rows(data):
    index, count, base, shots = index_layout(data)
    states = {(189, 178, 197): 0, (98, 137, 172): 1, (106, 165, 197): 3}
    replacements = {}
    for number in range(count):
        guid = data[index+20*number:index+20*number+16]
        if guid not in shots[92] and guid not in shots[93]:
            continue
        offset = base + unpack_from('<I', data, index+20*number+16)[0]
        if unpack_from('<HH', data, offset+7) != (310, 57):
            continue
        source = source_bitmap(data, number)
        state = states.get(source.getpixel((100, 25)))
        if state is None or any(guid in shot for i, shot in enumerate(shots) if i not in (92, 93)):
            raise ValueError(f'Unexpected safety row asset {number}')
        face = button_face(source, state)
        # The symbol is baked into the row. Its pixels differ from the original horizontal matte.
        lane = (50, 4, 102, 53)
        ink = Image.new('L', (lane[2]-lane[0], lane[3]-lane[1]))
        matte = source.load()
        ink.putdata([min(255, max(0, max(abs(a-b) for a, b in zip(matte[x, y], matte[114, y]))-8)*20)
                     for y in range(lane[1], lane[3]) for x in range(lane[0], lane[2])])
        face.paste(source.crop(lane), lane[:2], ink)
        replacements[number] = face
    if not replacements:
        raise ValueError('Missing safety and risk row art')
    return replace_bitmaps(data, replacements)


def navigation_settings(data):
    _, _, _, shots = index_layout(data)
    result = bytearray(data)
    system = shots[46]
    start = unpack_from('<I', data, 20)[0] + unpack_from('<I', data, 60 + 46 * 20)[0]
    matte = source_bitmap(data, 973)
    settings_backdrop = source_bitmap(data, 974)
    system_art = {}
    for at, text, current_y, y, event, states, symbol in (
            (0xd30, 0xd7a, 124, 138, 2, (184, 185, 887), 'satellite'),
            (0xc5b, 0xca5, 263, 243, 3, (194, 195, 891), 'document')):
        move_control(result, start, system, at, (251, current_y, 298, 108, event), (100, y, 600, 84))
        if unpack_from('<4I', system, text+7) != (84, 0, 282, 108):
            raise ValueError('Unexpected system tile caption geometry')
        pack_into('<4I', result, start+text+7, 77, 0, 287, 84)
        for state, number in enumerate(states):
            face = matte.crop((100, y, 700, y + 84))
            system_art[number] = feature(face, (0, 0, 600, 84), 13, symbol, (46, 42), 33, state,
                                         light_press=True, raster=True)
    for page, controls in SETTINGS.items():
        start = unpack_from('<I', data, 20)[0] + unpack_from('<I', data, 60 + page * 20)[0]
        for column, (offset, event) in enumerate(controls[:4]):
            x = 24 + column * 190
            move_control(result, start, shots[page], offset, (x, 87, 182, 57, event), (x, 79, 182, 57))
        offset, event = controls[-1]
        move_control(result, start, shots[page], offset, (658, 412, 129, 53, event), (656, 409, 129, 53))
    data = replace_bitmaps(bytes(result), system_art, resize_owners=(46,))
    data = isolated_art(data, gps_information(source_bitmap(data, 2041), settings_backdrop), (2041, (48,)))
    data = isolated_art(data, software_information(settings_backdrop), (2042, (103,)))
    for number, artwork in nav_setting_art(data).items():
        directory, _, _, owners = index_layout(data)
        guid = data[directory + number*20:directory + number*20+16]
        referenced = tuple(i for i in (*SETTINGS, 97, 112) if guid in owners[i])
        if referenced:
            data = isolated_art(data, artwork, (number, referenced))
    return safety_rows(refresh_native_icons(data, matte))


def label_art(source):
    # Keep the stock bitmap captions and remove the busy matte underneath their ink.
    output = Image.new('RGB', source.size, '#142740')
    ink = ImageOps.grayscale(source).point(lambda p: max(0, min(255, (p-87)*2)))
    output.paste((236, 245, 255), mask=ink)
    return output


def setting_popup(source):
    # Bright neutral frame pixels take the Settings palette. Keep the icon and label area.
    width, height = source.size
    palette = []
    for index, (r, g, b) in enumerate(source.get_flattened_data()):
        y, x = divmod(index, width)
        frame = x < 9 or x >= width-9 or y < 7 or y >= height*4//5
        if frame and r >= 76 and b >= r and 0 <= b-r < 53 and abs(r-g) < 38:
            light = (r+g+b)//3
            palette.append((28+light//7, 53+light//6, 80+light//5))
        else:
            palette.append((r,g,b))
    result = source.copy()
    result.putdata(palette)
    return result


def connectivity_settings(data):
    captions = (176,177,178,179,191,192,196,197,206,207,208,209,210,211,214,215,220,221,226,227)
    replacements = {number: label_art(source_bitmap(data, number)) for number in captions}
    for number in (247, 248, 249, 250, 251):
        replacements[number] = setting_popup(source_bitmap(data, number))
    return replace_bitmaps(data, replacements)


def av_settings(data):
    replacements = {}
    for number in (545,654):
        source = source_bitmap(data, number)
        if source.size != (800,400):
            raise ValueError('Unexpected sound settings size')
        result = Image.new('RGB', source.size, PAGE)
        draw = ImageDraw.Draw(result)
        draw.rounded_rectangle((16,16,783,310), 15, fill=SURFACE)
        draw.line((390,39,390,286), fill=EDGE)
        for y in (94, 159, 224):
            draw.line((423,y,760,y), fill='#1e344b')
        # Preserve the original seating grid and its live pointer coordinates.
        bounds = (89,40,324,288)
        result.paste(source.crop(bounds),bounds[:2])
        replacements[number] = result
    replacements[527] = label_art(source_bitmap(data,527))
    return replace_bitmaps(data, replacements)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--aa-settings', type=Path)
    parser.add_argument('--home-source', type=Path)
    parser.add_argument('--compiler', type=Path)
    parser.add_argument('--rom-exports', type=Path)
    parser.add_argument('--radio-grid', action='store_true')
    parser.add_argument('--destination-rail', action='store_true')
    parser.add_argument('--rebuild-av-bridge', action='store_true')
    parser.add_argument('--native-clock-row', action='store_true')
    map_style = parser.add_mutually_exclusive_group()
    map_style.add_argument('--map-controls', action='store_true', help='Reproduce the earlier icon-only map update')
    map_style.add_argument('--map-layout', action='store_true', help='Rearrange the native map controls and artwork')
    args = parser.parse_args()
    if args.home_source and not (args.compiler and args.rom_exports):
        parser.error('--home-source requires --compiler and --rom-exports')
    if args.native_clock_row and not args.home_source:
        parser.error('--native-clock-row requires --home-source')
    if args.rebuild_av_bridge and not (args.home_source and args.radio_grid):
        parser.error('--rebuild-av-bridge requires --home-source and --radio-grid')
    out = validate_output_scope(args.output)
    package = tuple((args.baseline/name).read_bytes() for name in ARCHIVE_NAMES)
    if tuple(sha256(data).hexdigest() for data in package) != SEALED:
        raise ValueError('Expected the sealed .061 Home qualification v4 APP')
    members = dict(app_files(*package))
    updated = {NAV: navigation_settings(members[NAV]), AV: av_settings(members[AV]),
               PHONE: connectivity_settings(members[PHONE])}
    if args.destination_rail:
        updated[NAV] = destination_rail(updated[NAV])
    if args.home_source:
        from build_gd13my_home_trial import AV_EXE, patch_av, patch_navigation
        from inspect_ce_pe import rom_exports
        sources = tuple((args.home_source/name).read_bytes() for name in ARCHIVE_NAMES)
        if tuple(sha256(data).hexdigest() for data in sources) != HOME_SOURCE_SHA:
            raise ValueError('Expected the sealed .061 navigation code source')
        original = dict(app_files(*sources))
        exports = rom_exports(args.rom_exports)
        updated[NAVI_EXE] = patch_navigation(original[NAVI_EXE], args.compiler, exports,
                                             native_clock=args.native_clock_row)
        if args.rebuild_av_bridge:
            from reflow_gd13my_av_layout import reflow_radio
            updated[AV_EXE] = reflow_radio(patch_av(original[AV_EXE], args.compiler, exports))
    if args.map_controls or args.map_layout:
        from build_gd13my_home_trial import center_map_clock
        updated[NAVI_EXE] = center_map_clock(updated.get(NAVI_EXE,members[NAVI_EXE]))
        if args.map_layout:
            from reflow_gd13my_map import reflow_map
            updated[NAV] = reflow_map(updated[NAV])
        else:
            updated[NAV] = refresh_map_icons(updated[NAV])
    if args.native_clock_row:
        updated[NAV] = other_clock_controls(updated[NAV])
        updated[LOCALE] = clock_locale(members[LOCALE])
    if args.radio_grid:
        from build_gd13my_home_trial import AV_EXE
        from reflow_gd13my_av_layout import reflow_radio_grid
        updated[AV_EXE] = reflow_radio_grid(updated.get(AV_EXE,members[AV_EXE]))
    if args.aa_settings:
        from build_gd13my_aa_lab import read_ce_app
        updated['/Application/NAVI/i30aa.exe'] = read_ce_app(args.aa_settings, dll=False)
    archive = repack(*package, updated, resize=tuple(updated))
    if dict(app_files(*archive)) != members | updated:
        raise ValueError('Settings APP did not round-trip')
    out.mkdir(parents=True, exist_ok=False)
    for name, data in zip(ARCHIVE_NAMES,archive,strict=True):
        with (out/name).open('xb') as output:
            output.write(data)
            output.flush()
            fsync(output.fileno())
    for name, data in zip(ARCHIVE_NAMES,archive,strict=True):
        if (out/name).read_bytes() != data:
            raise ValueError(f'Written APP file differs from the verified archive: {name}')


if __name__ == '__main__':
    main()
