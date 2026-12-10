"""Refine the .061 AV layout without changing its native events or camera assets."""

from struct import pack_into, unpack_from

import pefile
from PIL import Image, ImageChops, ImageDraw

from refine_gd13my_hmi_faces import KEY, gradient
from retheme_gd13my_gcf import AV_CAMERA_RESOURCES, AV_PROTECTED_SHOTS, index_layout
from retheme_gd13my_native_layout import replace_bitmaps, source_bitmap


# The constructor passes x in r3 and y on the stack to its button factory.
# Both artwork and hit detection use the resulting control's origin. Slots 3–8
# retain their event numbers, y coordinates, four states and 255-pixel widths.
PRESET_ORIGINS = (
    (0x5208C, 0xE3A03023, 0x520B8, 0xEB009C45),
    (0x52104, 0xE3A03000, 0x5214C, 0xEB009C20),
    (0x521A8, 0xE3A03023, 0x521D0, 0xEB009BFF),
    (0x52240, 0xE38330FE, 0x52260, 0xEB009BDB),
    (0x522A4, 0xE3893021, 0x522EC, 0xEB009BB8),
    (0x52344, 0xE38330FE, 0x5236C, 0xEB009B98),
)


def reflow_radio(stock):
    pe = pefile.PE(data=stock, fast_load=True)
    if pe.FILE_HEADER.Machine != 0x1C2 or pe.OPTIONAL_HEADER.ImageBase != 0x10000:
        raise ValueError('Unexpected GD13MY AV executable')
    updated = bytearray(stock)
    for index, (address, expected, call, expected_call) in enumerate(PRESET_ORIGINS):
        code = pe.get_offset_from_rva(address - 0x10000)
        factory = pe.get_offset_from_rva(call - 0x10000)
        if (unpack_from('<I', stock, code)[0] != expected or
                unpack_from('<I', stock, factory)[0] != expected_call):
            raise ValueError(f'Unexpected preset constructor at {address:#x}')
        # Two equal 25 px outer margins leave 240 px between control rectangles.
        pack_into('<I', updated, code, 0xE3A03019 if index < 3 else 0xE3A03F82)
    return bytes(updated)


def arm_mov(register, value):
    # A32 data-processing immediates encode an eight-bit value and an even rotation.
    for rotation in range(16):
        shift = rotation*2
        operand = ((value << shift) | (value >> (32-shift))) & 0xffffffff
        if operand < 256:
            return 0xe3a00000 | register << 12 | rotation << 8 | operand
    raise ValueError(f'Cannot encode {value} as an ARM immediate')


def reflow_radio_grid(stock):
    """Give FM and AM a frequency header above two native preset rows."""
    pe = pefile.PE(data=stock, fast_load=True)
    if pe.FILE_HEADER.Machine != 0x1C2 or pe.OPTIONAL_HEADER.ImageBase != 0x10000:
        raise ValueError('Unexpected GD13MY AV executable')
    updated = bytearray(stock)

    def set_word(address, original, replacement):
        offset = pe.get_offset_from_rva(address - 0x10000)
        if unpack_from('<I', stock, offset)[0] != original:
            raise ValueError(f'Unexpected radio control instruction at {address:#x}')
        pack_into('<I', updated, offset, replacement)

    for i, (address, _, call, expected_call) in enumerate(PRESET_ORIGINS):
        set_word(call, expected_call, expected_call)
        set_word(address, 0xe3a03019 if i < 3 else 0xe3a03f82, arm_mov(3, (8,272,536)[i%3]))
    # x and y are fed to 791d4 for both painting and hit-testing. Align all
    # numeral strips on the left with the OEM frequency caption lane beside them.
    for address, original, register, value in (
            (0x52084, 0xe3a0b057, 11, 190), (0x52100, 0xe3a0e0c1, 14, 190),
            (0x52190, 0xe383402b, 4, 190), (0x52230, 0xe3a0e057, 14, 300),
            (0x522c4, 0xe3a0e0c1, 14, 300), (0x52334, 0xe3a03c01, 4, 300),
            (0x52080, 0xe3a0a0a1, 10, 22), (0x52130, 0xe3a0a0a1, 10, 22),
            (0x521a4, 0xe3a0a0a1, 10, 22), (0x5207c, 0xe3a0901e, 9, 108),
            (0x5213c, 0xe3a0901e, 9, 108),
            # Radio text controls 4 through 7 retain their source buffers.
            (0x52584, 0xe3a0a0e5, 10, 103), (0x52588, 0xe3a0b0ff, 11, 231),
            (0x525f8, 0xe3a0bf43, 11, 142), (0x5264c, 0xe3a0b0ca, 11, 171),
            (0x52640, 0xe3a00064, 0, 35), (0x526cc, 0xe3a09078, 9, 35),
    ):
        set_word(address, original, arm_mov(register,value))
    set_word(0x525fc, 0xe38140d1, 0xe38140b9)
    return bytes(updated)


def quiet_unavailable_row(source):
    if source.size != (2528,57) or source.getpixel((0,0)) != KEY:
        raise ValueError('Unexpected AV list strip')
    width = source.width // 4
    offset = width * 2
    disabled = source.crop((offset,0,offset+width,source.height))
    difference = ImageChops.difference(disabled,Image.new('RGB',disabled.size,KEY))
    mask = ImageChops.lighter(ImageChops.lighter(difference.getchannel('R'),difference.getchannel('G')),
                              difference.getchannel('B')).point(lambda value: 255 if value else 0)
    bounds = mask.getbbox()
    if not bounds:
        raise ValueError('Missing unavailable row silhouette')
    face = gradient(disabled.size,('#657e96','#536a82'))
    x,y,right,bottom = bounds
    ImageDraw.Draw(face).rounded_rectangle((x,y,right-1,bottom-1),9,outline='#526b83')
    result = source.copy()
    result.paste(face,(offset,0),mask)
    return result


def sound_surface(source):
    if source.size != (800,400):
        raise ValueError('Unexpected sound settings panel')
    result = Image.new('RGB',source.size,'#101b29')
    draw = ImageDraw.Draw(result)
    draw.rounded_rectangle((16,16,372,310),16,fill='#16283b',outline='#466888')
    draw.rounded_rectangle((407,16,791,310),16,fill='#16283b',outline='#466888')
    # The baked seating and stock crosshair anchor share the balance input grid.
    bounds = (89,40,324,288)
    frame = source.crop(bounds)
    mask = Image.new('L',frame.size)
    ImageDraw.Draw(mask).rounded_rectangle((0,0,frame.width-1,frame.height-1),22,fill=255)
    result.paste(frame,bounds[:2],mask)
    return result


def reflow_av_resources(data):
    index,_,_,shots = index_layout(data)
    replacements = {n:quiet_unavailable_row(source_bitmap(data,n)) for n in (68,538)}
    replacements.update({n:sound_surface(source_bitmap(data,n)) for n in (545,654)})
    for n in replacements:
        guid = data[index+20*n:index+20*n+16]
        if n in AV_CAMERA_RESOURCES or any(guid in shots[i] for i in AV_PROTECTED_SHOTS):
            raise ValueError(f'Protected camera asset {n}')
    return replace_bitmaps(data,replacements)
