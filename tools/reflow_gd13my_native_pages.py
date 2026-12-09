"""Reflow the two native destination pickers and style the map quick-menu rail."""
from struct import pack_into, unpack_from

from PIL import Image, ImageDraw
from refine_gd13my_hmi_faces import feature, gradient, NAVY
from refine_gd13my_native_icons import DESTINATION_NAMES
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

def reflow_navigation(data):
    from probe_gd13my_native_layout import SLOTS, menu

    # The idle-map LCD showed three dimmed route commands split across two rows.
    # Group them below the three always-available navigation functions.
    slots = dict(SLOTS)
    slots.update({3: (24, 86), 1: (536, 228), 15: (536, 228)})
    return quick_panel(system_page(reflow_pickers(menu(data, slots))))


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
