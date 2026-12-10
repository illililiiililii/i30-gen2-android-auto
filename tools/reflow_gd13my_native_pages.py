"""Reflow the two native destination pickers and style the map quick-menu rail."""
from struct import pack_into, unpack_from

from PIL import Image, ImageDraw
from refine_gd13my_hmi_faces import feature, gradient, NAVY, PAPER
from refine_gd13my_native_icons import DESTINATION_NAMES, icon
from retheme_gd13my_gcf import index_layout
from retheme_gd13my_native_layout import DESTINATION, replace_bitmaps, source_bitmap
from retheme_gd13my_remaining_ui import transparent

# Both pages share these art GUIDs. Each has its own event IDs and parent-relative captions.
BOOKMARK_CONTROLS = (0x1910, 0x1aba, 0x19e5, 0x2299, 0x17fc, 0x2391, 0x21c4, 0x20cc)
# Two columns: direct lookup on the left, saved and recent choices on the right.
POSITIONS = ((25,86),(25,165),(25,244),(413,86),(413,165),(413,244),(413,323),(25,323))
WIDTH, HEIGHT = 362, 74


def reflow_pickers(data):
    index, _, _, shots = index_layout(data)
    result = bytearray(data)
    art = {}
    matte = source_bitmap(data, 973)
    for i, (control, reference, old_xy, states, symbol) in enumerate(DESTINATION):
        x, y = POSITIONS[i]
        for state, number in enumerate(states):
            tile = matte.crop((x,y,x+WIDTH,y+HEIGHT))
            art[number] = feature(tile,(0,0,WIDTH,HEIGHT),16,DESTINATION_NAMES.get(symbol,symbol),
                                  (40,HEIGHT//2),32,state,light_press=True)
        for shot_index, offset in ((9,control),(29,BOOKMARK_CONTROLS[i])):
            shot = shots[shot_index]
            base = unpack_from('<I',data,20)[0] + unpack_from('<I',data,60+20*shot_index)[0]
            old = unpack_from('<5H',shot,offset+12)
            if shot_index == 9 and old != (*old_xy,220,90,reference[-1]):
                raise ValueError(f'Unexpected native destination event {old}')
            # The next native widget starts after the last state GUID; inspect only this widget's children.
            guid = data[index+20*states[0]:index+20*states[0]+16]
            limit = shot.find(guid,offset,offset+420)
            if limit < 0:
                raise ValueError(f'Unexpected control owner {shot_index}/{offset:#x}')
            children = [j for j in range(offset+22,limit)
                        if shot[j:j+3] in (bytes((9,58,0)),bytes((9,60,0)))]
            if not children:
                raise ValueError('Missing native localized caption')
            for j in children:
                pack_into('<4I',result,base+j+7,78,8,WIDTH-30,HEIGHT-8)
            pack_into('<4H',result,base+offset+12,x,y,WIDTH,HEIGHT)
    return replace_bitmaps(bytes(result),art,resize_owners=(9,29))


def system_page(data):
    # The relocated LCD revealed rectangular edges from the former matte coordinates.
    result = bytearray(data)
    shot_index = 46
    start = unpack_from('<I', data, 20)[0] + unpack_from('<I', data, 60 + 20*shot_index)[0]
    matte = source_bitmap(data,973)
    replacements = {}
    for offset,caption,old_x,y,event,states,symbol in (
            (0xd30,0xd7a,46,124,2,(184,185,887),'satellite'),
            (0xc5b,0xca5,455,263,3,(194,195,891),'document')):
        if unpack_from('<5H',data,start+offset) != (old_x,216,298,108,event):
            raise ValueError('Unexpected system information control')
        x = 251
        pack_into('<2H',result,start+offset,x,y)
        pack_into('<4I',result,start+caption+7,84,0,282,108)
        for state,n in enumerate(states):
            face = matte.crop((x,y,x+298,y+108))
            replacements[n] = feature(face,(0,0,298,108),18,symbol,(45,54),35,state,light_press=True)
    return replace_bitmaps(bytes(result),replacements)


def quick_panel(data):
    """Map plus the driver's five OEM shortcuts, using the existing overlay window."""
    result = bytearray(data)
    shot_id = 75
    shot = index_layout(data)[3][shot_id]
    start = unpack_from('<I',data,20)[0] + unpack_from('<I',data,60+20*shot_id)[0]
    old_panel = (6,62,183,331)
    bounds = (6,112,322,195)
    for offset in (20,196):
        if unpack_from('<4H',shot,offset) != old_panel:
            raise ValueError('Unexpected map shortcut clipping or background geometry')
        pack_into('<4H',result,start+offset,*bounds)

    # Native shortcuts 1–5 followed by the editor. Their IDs also select saved actions.
    offsets = (0x577,0x14e,0x223,0x2f8,0x3cd,0x4a2)
    ids = (9,19,20,21,22,17)
    width,height = 150,55
    for i,(offset,event) in enumerate(zip(offsets,ids)):
        if unpack_from('<5H',shot,offset+12) != (14,70+52*i,168,52,event):
            raise ValueError('Unexpected map shortcut hit region')
        pack_into('<4H',result,start+offset+12,14+156*(i%2),120+62*(i//2),width,height)

    panel = Image.new('RGB',bounds[2:],transparent(source_bitmap(data,1920)))
    ImageDraw.Draw(panel).rounded_rectangle((0,0,panel.width-1,panel.height-1),12,
                                            fill='#142a40',outline='#6689ae')
    art = {1920:panel}
    for number,pressed in ((1921,True),(1922,False),(1923,True),(1924,False)):
        colors = ('#446c91','#274765','#a1c9ea') if pressed else NAVY[0]
        face = gradient((width,height),colors)
        mask = Image.new('L',face.size)
        rect = (0,0,width-1,height-1)
        ImageDraw.Draw(mask).rounded_rectangle(rect,9,fill=255)
        ImageDraw.Draw(face).rounded_rectangle(rect,9,outline=colors[2])
        out = Image.new('RGB',face.size,'#142a40')
        out.paste(face,(0,0),mask)
        art[number] = out
    return replace_bitmaps(bytes(result),art,resize_owners=(shot_id,))


def address_picker(data):
    shot_id = 109
    shot = index_layout(data)[3][shot_id]
    start = unpack_from('<I', data, 20)[0] + unpack_from('<I', data, 60 + 20*shot_id)[0]
    result = bytearray(data)
    width, height = 366, 96
    replacements = {2083: Image.new('RGB', (1, 1), transparent(source_bitmap(data, 2083)))}
    banner = (96, 86, 628, 92, 27)
    if unpack_from('<5H', shot, 0x58d) != banner or shot[0x581] != 12:
        raise ValueError('Unexpected address page ornament')
    pack_into('<4H', result, start+0x58d, 0, 479, 1, 1)

    controls = (
        (0x239, (106,203,297,67,13), (24,132), 2156, 'street-address'),
        (0x30e, (419,203,297,67,24), (410,132), 2160, 'street-search'),
        (0x3e3, (106,296,297,67,25), (24,246), 2164, 'home'),
        (0x4b8, (419,296,297,67,26), (410,246), 2168, 'parcel'),
    )
    for offset,old,position,first,symbol in controls:
        if unpack_from('<5H', shot, offset) != old:
            raise ValueError('Unexpected native address event')
        caption = offset+0x4a
        if shot[caption:caption+3] != b'\x09\x3c\x00' or unpack_from('<4I',shot,caption+7) != (60,0,297,67):
            raise ValueError('Unexpected address action caption')
        pack_into('<4H', result, start+offset, *position, width, height)
        pack_into('<4I', result, start+caption+7, 78, 0, width-14, height)
        count = 3 if first == 2168 else 4
        for state,number in zip((2,0,1,3)[:count],range(first,first+count),strict=True):
            colors = PAPER[state]
            face = gradient((width,height), colors)
            bounds = (0,0,width-1,height-1)
            mask = Image.new('L',face.size)
            ImageDraw.Draw(mask).rounded_rectangle(bounds,14,fill=255)
            ImageDraw.Draw(face).rounded_rectangle(bounds,14,outline=colors[2])
            key = transparent(source_bitmap(data,number))
            art = Image.new('RGB',face.size,key)
            art.paste(face,(0,0),mask)
            icon(art,symbol,(38,height//2),32,(78,100,119) if state == 2 else (23,50,76))
            replacements[number] = art
    # OEM's additional frame for the first action uses the same capture rectangle.
    replacements[2155] = replacements[2158]
    return replace_bitmaps(bytes(result), replacements, resize_owners=(shot_id,))


def version_page(data):
    shot_id = 103
    shot = index_layout(data)[3][shot_id]
    start = unpack_from('<I', data, 20)[0] + unpack_from('<I', data, 60 + 20*shot_id)[0]
    result = bytearray(data)
    for label,value in ((0x427,0x466),(0x53b,0x57a),(0x64f,0x68e),(0x763,0x7a2)):
        if unpack_from('<4I',shot,label+7) != (15,0,550,29) or unpack_from('<4I',shot,value+7) != (273,0,700,29):
            raise ValueError('Unexpected software version fields')
        pack_into('<4I',result,start+label+7,18,0,249,29)
        pack_into('<4I',result,start+value+7,269,0,742,29)

    matte = source_bitmap(data,974)
    draw = ImageDraw.Draw(matte)
    draw.rounded_rectangle((23,98,776,275),12,fill='#142538',outline='#466781')
    for y in (142,186,230):
        draw.line((37,y,762,y), fill='#314e67')
    draw.rounded_rectangle((23,288,776,397),12,fill='#121e2c')
    return replace_bitmaps(bytes(result), {2042: matte})


def configuration_tabs(data):
    pages = {
        50: ((0x1baa,148),(0x1c7f,149),(0x1d54,150),(0x26fb,163)),
        51: ((0x8d6,39),(0x9ab,40),(0xa80,41),(0x150c,54)),
        52: ((0x1111,71),(0x11e6,72),(0xb2,73),(0x1f4e,88)),
        91: ((0x429,3),(0x4fe,4),(0x5d3,5),(0x8e8,9)),
    }
    shots = index_layout(data)[3]
    result = bytearray(data)
    for shot_id, tabs in pages.items():
        start = unpack_from('<I', data, 20)[0] + unpack_from('<I', data, 60 + 20*shot_id)[0]
        for column,(offset,event) in enumerate(tabs):
            old = (24+159*column,87,154,57,event)
            if unpack_from('<5H',shots[shot_id],offset) != old:
                raise ValueError('Unexpected navigation settings tab')
            pack_into('<4H',result,start+offset,24+190*column,87,182,57)
    replacements = {number: source_bitmap(data,number).resize((182,57),Image.Resampling.NEAREST)
                    for number in (1398,1399,1400)}
    return replace_bitmaps(bytes(result),replacements,resize_owners=tuple(pages))


def search_result_rows(data):
    """Keep both native result captions inside the 68-pixel result row."""
    shot_id = 17
    shot = index_layout(data)[3][shot_id]
    start = unpack_from('<I', data, 20)[0] + unpack_from('<I', data, 60 + 20*shot_id)[0]
    result = bytearray(data)
    for title, description in ((0x1434,0x1473),(0x1a58,0x1a97),(0x1c30,0x1c6f),(0x1e08,0x1e47)):
        if (unpack_from('<4I',shot,title+7) != (51,0,390,45) or
                unpack_from('<4I',shot,description+7) != (51,35,390,71)):
            raise ValueError('Unexpected native search result captions')
        pack_into('<4I',result,start+title+7,48,2,390,36)
        pack_into('<4I',result,start+description+7,48,34,390,65)
    return bytes(result)


def reflow_navigation(data):
    from probe_gd13my_native_layout import SLOTS, menu

    # The idle-map LCD showed three dimmed route commands split across two rows.
    # Group them below the three always-available navigation functions.
    slots = dict(SLOTS)
    slots.update({3: (24, 86), 1: (536, 228), 15: (536, 228)})
    reflowed = quick_panel(system_page(reflow_pickers(menu(data, slots))))
    rich_pages = configuration_tabs(version_page(address_picker(reflowed)))
    return search_result_rows(rich_pages)


def main():
    import argparse
    from hashlib import sha256
    from pathlib import Path
    from probe_gd13my_native_layout import SEALED
    from retheme_gd13my_gcf import ARCHIVE_NAMES, NAV, app_files, repack, validate_output_scope

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    target = validate_output_scope(args.output)
    parts = tuple((args.baseline / n).read_bytes() for n in ARCHIVE_NAMES)
    if tuple(sha256(p).hexdigest() for p in parts) != SEALED:
        raise ValueError('Expected the local 0e72c4f APP')
    files = dict(app_files(*parts))
    nav = reflow_navigation(files[NAV])
    package = repack(*parts, {NAV: nav})
    target.mkdir(parents=True, exist_ok=False)
    for name, data in zip(ARCHIVE_NAMES, package, strict=True):
        (target / name).write_bytes(data)


if __name__ == '__main__':
    main()
