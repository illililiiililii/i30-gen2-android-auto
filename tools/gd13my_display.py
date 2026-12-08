"""Capture OMAP35x DISPC LCD scanout for GD13MY graphics and video planes."""

from hashlib import sha256
import struct
import zlib

from gd13my_mmio import ResetBank

BASE = 0x48050000  # DSS and DISPC share a 4 KiB host mapping.
DISPC = 0x400
CONTROL = 0x40
CONFIG, TRANS_COLOR, GLOBAL_ALPHA = 0x44, 0x54, 0x74
GFX_DESTINATION_KEY = 1 << 10
KEY_SELECTION_MASK = 3 << 10
LCD_ALPHA_ENABLE = 1 << 18
GFX_BA0, GFX_POSITION, GFX_SIZE = 0x80, 0x88, 0x8c
GFX_ATTRIBUTES, GFX_ROW_INC, GFX_PIXEL_INC = 0xa0, 0xac, 0xb0
VID1_REGISTERS = (0xbc, 0xc4, 0xc8, 0xcc, 0xd8, 0xdc)
VIDEO_PLANES = (0xbc, 0x14c)
UYVY422 = 11
RGB565 = tuple(bytes(((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)))
               for r in range(32) for g in range(64) for b in range(32))
RED_HIGH = bytes((value & 0xf8) for value in range(256))
GREEN_HIGH = bytes(value >> 5 for value in range(256))
GREEN_LOW = bytes((value << 3) & 0xe0 for value in range(256))
BLUE_LOW = bytes(value >> 3 for value in range(256))
RGB565_RED = bytes(RGB565[value << 8][0] for value in range(256))
RGB565_BLUE = bytes(RGB565[value][2] for value in range(256))
RGB565_GREEN_HIGH = bytes(RGB565[value << 8][1] & 0xe3 for value in range(256))
RGB565_GREEN_LOW = bytes(RGB565[value][1] & 0x1c for value in range(256))
CALIBRATION_POINTS = ((400, 240), (160, 96), (160, 384), (640, 384), (640, 96))
CALIBRATION_CONFIRM = 'c30666c90ba67003b85bc2c71742ef4741c1ddffb037f324718fcca543af53e2'


def png(width, height, rows):
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))

    header = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    # Compress live LCD frames for latency. The decoded pixels are identical.
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) +
            chunk(b'IDAT', zlib.compress(rows, level=1)) + chunk(b'IEND', b''))


def scanout_png(width, height, frame):
    header = f'P6\n{width} {height}\n255\n'.encode('ascii')
    pixels = memoryview(frame)[len(header):]
    stride = width * 3
    return png(width, height, b''.join(b'\0' + pixels[start:start + stride]
                                      for start in range(0, len(pixels), stride)))


def uyvy_layout(registers, lcd_width, lcd_height, contains_ram):
    base, position, output, attributes, row_inc, pixel_inc, picture = registers
    if (attributes & 0x1f != ((UYVY422 << 1) | 1) or
            pixel_inc != 1 or not 1 <= row_inc <= 16384):
        return None
    x, y = position & 0x7ff, (position >> 16) & 0x7ff
    width, height = (output & 0x7ff) + 1, ((output >> 16) & 0x7ff) + 1
    source_width, source_height = (picture & 0x7ff) + 1, ((picture >> 16) & 0x7ff) + 1
    if (width != source_width and not attributes & (1 << 5) or
            height != source_height and not attributes & (1 << 6)):
        return None
    stride = source_width * 2 + row_inc - 1
    span = stride * (source_height - 1) + source_width * 2
    if (not base or source_width % 2 or x + width > lcd_width or y + height > lcd_height or
            span > 16 * 1024 * 1024 or not contains_ram(base, span)):
        return None
    return base, x, y, width, height, source_width, source_height, stride, span


def uyvy_rgb_software(source, width, height, stride):
    """BT.601 limited-range conversion for the .061 UYVY overlay."""
    rgb = bytearray(width * height * 3)
    index = 0
    for row in range(height):
        for u, y0, v, y1 in struct.iter_unpack('4B', source[row * stride:row * stride + width * 2]):
            d, e = u - 128, v - 128
            red, green, blue = 409 * e + 128, -100 * d - 208 * e + 128, 516 * d + 128
            for luma in (y0, y1):
                c = 298 * (luma - 16)
                rgb[index] = max(0, min(255, (c + red) >> 8))
                rgb[index + 1] = max(0, min(255, (c + green) >> 8))
                rgb[index + 2] = max(0, min(255, (c + blue) >> 8))
                index += 3
    return rgb


class UyvyConverter:
    def __init__(self):
        from av import FFmpegError, VideoFrame
        from av.video.reformatter import VideoReformatter

        self.new_frame = VideoFrame
        self.reformatter = VideoReformatter()
        self.error = FFmpegError
        self.frame = None

    def __call__(self, source, width, height, stride, output=None):
        if self.frame is None or (self.frame.width, self.frame.height) != (width, height):
            self.frame = self.new_frame(width, height, 'uyvy422')
        plane = self.frame.planes[0]
        packed_width = width * 2
        if stride == plane.line_size == packed_width:
            plane.update(source)
        else:
            padding = bytes(plane.line_size - packed_width)
            plane.update(b''.join(source[start:start + packed_width] + padding
                                  for start in range(0, len(source), stride)))
        try:
            out_width, out_height = output or (width, height)
            converted = self.reformatter.reformat(self.frame, width=out_width, height=out_height,
                                                  format='rgb24', src_colorspace='ITU601')
        except self.error as exc:
            raise ValueError('Native UYVY conversion failed') from exc
        plane = converted.planes[0]
        pixels = memoryview(plane)
        row_bytes = out_width * 3
        if plane.line_size == row_bytes:
            return pixels[:row_bytes * out_height]
        return b''.join(pixels[start:start + row_bytes]
                        for start in range(0, plane.line_size * out_height, plane.line_size))


class LcdDisplay(ResetBank):
    def __init__(self):
        super().__init__(DISPC + 0x10, DISPC + 0x14)
        self.active = None
        self.video = None
        self.uyvy = ()
        self.color_key = None
        self.global_alpha = None
        self._last_scanout = None
        self._last_capture = None
        self._png_frame = self._png_data = None
        self.uyvy_converter = None

    def reg(self, offset):
        return self.read(DISPC + offset, 4)

    def latch(self):
        self.active = tuple(self.reg(r) for r in (GFX_BA0, GFX_POSITION, GFX_SIZE, GFX_ATTRIBUTES,
                                                 GFX_ROW_INC, GFX_PIXEL_INC))
        self.video = tuple(self.reg(r) for r in VID1_REGISTERS)
        self.uyvy = tuple(tuple(self.reg(plane + off) for off in (0, 8, 12, 16, 28, 32, 40))
                          for plane in VIDEO_PLANES)
        config, key = self.reg(CONFIG), self.reg(TRANS_COLOR)
        self.color_key = key if config & KEY_SELECTION_MASK == GFX_DESTINATION_KEY and key <= 0xffff else None
        alpha = self.reg(GLOBAL_ALPHA)
        self.global_alpha = (alpha & 255, alpha >> 16 & 255) if config & LCD_ALPHA_ENABLE else None

    def write(self, offset, size, value):
        if offset == self.reset and value & 2:
            self.active = None
            self.video, self.uyvy = None, ()
        if offset == DISPC + 0x18 and size == 4:
            value = self.reg(0x18) & ~value
        if offset == DISPC + CONTROL and size == 4:
            if not value & 1:
                self.active = None
                self.video, self.uyvy = None, ()
            elif value & (1 << 5) or not self.reg(CONTROL) & 1:
                self.latch()
            value &= ~(1 << 5)  # Latch GOLCD immediately. No scanout interrupts.
        super().write(offset, size, value)

    @staticmethod
    def layout(registers, contains_ram):
        if registers is None:
            return None, 'lcd_disabled_or_unconfigured'
        base, xy, size, attributes, row_inc, pixel_inc = registers
        if not attributes & 1:
            return None, 'graphics_plane_disabled'
        if (attributes >> 1) & 15 != 6 or xy != 0 or pixel_inc != 1 or not 1 <= row_inc <= 16384:
            return None, 'unsupported_graphics_layout'
        width, height = (size & 0x7ff) + 1, ((size >> 16) & 0x7ff) + 1
        stride = width * 2 + row_inc - 1
        span = stride * (height - 1) + width * 2
        if not base or span > 16 * 1024 * 1024 or not contains_ram(base, span):
            return None, 'framebuffer_outside_ram'
        return (base, width, height, stride, span), 'captured'

    def copy_map_to_video(self, rgb, width, height, write_ram, contains_ram):
        if self.active is None or self.color_key is None or len(rgb) != width * height * 3:
            return False
        video, _ = self.layout(self.video, contains_ram)
        if video is None or video[1:3] != (width, height):
            return False
        base, _, _, stride, _ = video
        packed = bytearray(width * height * 2)
        green = rgb[1::3]
        # Combine whole byte lanes in native code. Discarded RGB bits are
        # truncated exactly as in the guest's packed RGB565 layout.
        low = int.from_bytes(green.translate(GREEN_LOW), 'little') | int.from_bytes(
            rgb[2::3].translate(BLUE_LOW), 'little')
        high = int.from_bytes(rgb[::3].translate(RED_HIGH), 'little') | int.from_bytes(
            green.translate(GREEN_HIGH), 'little')
        packed[::2] = low.to_bytes(width * height, 'little')
        packed[1::2] = high.to_bytes(width * height, 'little')
        row_bytes = width * 2
        rows = (packed[start:start + row_bytes]
                for start in range(len(packed) - row_bytes, -1, -row_bytes))
        if stride == row_bytes:
            write_ram(base, b''.join(rows))
        else:
            for row, data in enumerate(rows):
                write_ram(base + row * stride, bytes(data))
        return True

    def capture(self, read_ram, contains_ram):
        report, frame = self.capture_rgb(read_ram, contains_ram)
        if frame is None:
            self._png_frame = self._png_data = None
            return report, None
        if frame is not self._png_frame:
            self._png_data = scanout_png(report['width'], report['height'], frame)
            self._png_frame = frame
        return report, self._png_data

    def convert_uyvy(self, source, width, height, stride, output):
        if self.uyvy_converter is None:
            try:
                self.uyvy_converter = UyvyConverter()
            except (ImportError, OSError):
                self.uyvy_converter = uyvy_rgb_software
        try:
            if isinstance(self.uyvy_converter, UyvyConverter):
                return self.uyvy_converter(source, width, height, stride, output)
        except (ValueError, RuntimeError, OSError):
            self.uyvy_converter = uyvy_rgb_software
        pixels = self.uyvy_converter(source, width, height, stride)
        if output == (width, height):
            return pixels
        out_width, out_height = output
        columns = tuple(3 * (column * width // out_width) for column in range(out_width))
        rows = [b''.join(pixels[start + column:start + column + 3] for column in columns)
                for start in range(0, height * width * 3, width * 3)]
        return b''.join(rows[row * height // out_height] for row in range(out_height))

    def capture_rgb(self, read_ram, contains_ram):
        layout, status = self.layout(self.active, contains_ram)
        if layout is None:
            self._last_scanout = self._last_capture = None
            return {'status': status}, None
        base, width, height, stride, span = layout
        # Unicorn already returns a detached bytearray snapshot. Converting it
        # to bytes duplicates the full 800x480 plane on every LCD poll.
        source = read_ram(base, span)
        video, _ = self.layout(self.video, contains_ram)
        backdrop = None
        key = self.color_key
        key_bytes = None
        if video is not None and video[1:3] == (width, height) and key is not None:
            candidate_key = struct.pack('<H', key)
            if candidate_key in source:
                backdrop = read_ram(video[0], video[4])
                key_bytes = candidate_key
        overlays = []
        for layer, registers in enumerate(self.uyvy):
            plane = uyvy_layout(registers, width, height, contains_ram)
            if plane is not None:
                overlays.append((layer, plane, read_ram(plane[0], plane[-1])))
        scanout = (layout, source, video if backdrop is not None else None, backdrop, key, overlays)
        if scanout == self._last_scanout and self.global_alpha == self._last_alpha:
            report, frame = self._last_capture
            return report.copy(), frame
        row_bytes = width * 2
        if stride == row_bytes and backdrop is None:
            packed = source
        else:
            words = struct.Struct(f'<{width}H')
            key_row = key_bytes * width if key_bytes is not None else None
            rows = []
            for row in range(height):
                start = row * stride
                pixels = source[start:start + row_bytes]
                if key_bytes is not None and key_bytes in pixels:
                    video_start = row * video[3]
                    if pixels == key_row:
                        pixels = backdrop[video_start:video_start + row_bytes]
                    else:
                        front = words.unpack(pixels)
                        if key in front:
                            behind = words.unpack_from(backdrop, video_start)
                            pixels = words.pack(*(v if p == key else p for p, v in zip(front, behind)))
                rows.append(pixels)
            packed = b''.join(rows)
        low, high = packed[::2], packed[1::2]
        green = int.from_bytes(high.translate(RGB565_GREEN_HIGH), 'little') | int.from_bytes(
            low.translate(RGB565_GREEN_LOW), 'little')
        header = f'P6\n{width} {height}\n255\n'.encode('ascii')
        rgb = bytearray(len(header) + width * height * 3)
        rgb[:len(header)] = header
        rgb[len(header)::3] = high.translate(RGB565_RED)
        rgb[len(header) + 1::3] = green.to_bytes(width * height, 'little')
        rgb[len(header) + 2::3] = low.translate(RGB565_BLUE)
        for layer, (_, x, y, w, h, source_w, source_h, video_stride, _), data in overlays:
            graphics_alpha, video_alpha = self.global_alpha or (255, 255)
            if layer == 0:
                video_alpha = 255
            if not video_alpha:
                continue
            mask = struct.pack('<H', key) if key is not None and graphics_alpha else None
            if self.global_alpha is not None and graphics_alpha == 255 and mask is None:
                continue
            overlay = self.convert_uyvy(data, source_w, source_h, video_stride, (w, h))
            uniform_alpha = 255 if self.global_alpha is None else 255 - graphics_alpha
            if mask is None and uniform_alpha == video_alpha == 255 and (x, y, w, h) == (0, 0, width, height):
                rgb[len(header):] = overlay
                continue
            key_row = mask * w if mask is not None else None
            opaque_keys = (mask is not None and video_alpha == 255 and
                           (self.global_alpha is None or uniform_alpha == 0))
            if opaque_keys:
                low_key, high_key = (bytes(255 if value == byte else 0 for value in range(256)) for byte in mask)
                rgb_selector = bytearray(w * 3)
            for row in range(h):
                dst = len(header) + ((y + row) * width + x) * 3
                src = row * w * 3
                start = (y + row) * stride + x * 2
                keyed = source[start:start + w * 2] if mask is not None else None
                if (keyed is not None and keyed == key_row or keyed is None and uniform_alpha == 255) and video_alpha == 255:
                    rgb[dst:dst + w * 3] = overlay[src:src + w * 3]
                    continue
                if opaque_keys:
                    if mask in keyed:
                        # Match each byte lane of the same RGB565 pixel.
                        low = int.from_bytes(keyed[::2].translate(low_key), 'little')
                        high = int.from_bytes(keyed[1::2].translate(high_key), 'little')
                        match = low & high
                        if match:
                            selected = match.to_bytes(w, 'little')
                            rgb_selector[::3] = rgb_selector[1::3] = rgb_selector[2::3] = selected
                            selector = int.from_bytes(rgb_selector, 'little')
                            foreground = int.from_bytes(rgb[dst:dst + w * 3], 'little')
                            background = int.from_bytes(overlay[src:src + w * 3], 'little')
                            merged = foreground ^ ((foreground ^ background) & selector)
                            rgb[dst:dst + w * 3] = merged.to_bytes(w * 3, 'little')
                    continue
                if uniform_alpha == 0 and mask not in keyed:
                    continue
                for col in range(w):
                    effective_alpha = uniform_alpha
                    if keyed is not None and keyed[col * 2:col * 2 + 2] == mask:
                        effective_alpha = 255
                    elif keyed is not None and self.global_alpha is None:
                        effective_alpha = 0
                    strength = effective_alpha * video_alpha // 255
                    if strength == 255:
                        rgb[dst + col * 3:dst + col * 3 + 3] = overlay[src + col * 3:src + col * 3 + 3]
                    elif strength:
                        for component in range(3):
                            off = col * 3 + component
                            rgb[dst + off] = (rgb[dst + off] * (255 - strength) + overlay[src + off] * strength + 127) // 255
        report = {'status': 'captured', 'base': hex(base), 'width': width, 'height': height,
                  'stride': stride, 'uniform': packed == packed[:2] * (width * height)}
        if overlays:
            report.update(uyvy_planes=len(overlays), uniform=rgb[len(header):] == rgb[len(header):len(header) + 3] *
                          (width * height))
        frame = bytes(rgb)
        self._last_scanout = scanout
        self._last_alpha = self.global_alpha
        self._last_capture = report.copy(), frame
        return report, frame

    @staticmethod
    def scanout_pixel(scanout, x, y):
        layout, source, video, backdrop, color_key, _ = scanout
        offset = y * layout[3] + x * 2
        value = int.from_bytes(source[offset:offset + 2], 'little')
        if backdrop is not None and value == color_key:
            offset = y * video[3] + x * 2
            return int.from_bytes(backdrop[offset:offset + 2], 'little')
        return value

    def scanout_matches(self, width, height, samples):
        scanout = self._last_scanout
        if scanout and scanout[-1] and scanout[0][1:3] == (width, height):
            frame = self._last_capture[1]
            start = len(frame) - width * height * 3
            return all(frame[start + (y * width + x) * 3:start + (y * width + x) * 3 + 3] == color
                       for x, y, color in samples)
        return bool(scanout and scanout[0][1:3] == (width, height) and all(
            RGB565[self.scanout_pixel(scanout, x, y)] == color for x, y, color in samples))

    def calibration_contact(self, visited):
        """Recognize the stock .061 calibration screens on the LCD scanout."""
        if self._last_scanout is None or self._last_scanout[-1]:
            return None
        _, width, height, _, _ = self._last_scanout[0]
        if (width, height) != (800, 480):
            return None

        def pixel(x, y):
            return self.scanout_pixel(self._last_scanout, x, y)

        if any(pixel(x, y) != 0xffff for x, y in ((18, 18), (18, 461), (781, 461))):
            return None
        if len(visited) == len(CALIBRATION_POINTS):
            digest = sha256()
            for y in range(18, 82):
                for x in range(570, 798):
                    digest.update(RGB565[pixel(x, y)])
            return (400, 230) if digest.hexdigest() == CALIBRATION_CONFIRM else None
        for x, y in CALIBRATION_POINTS:
            if (x, y) in visited:
                continue
            arms = ((x + 12, y), (x - 12, y), (x, y + 12), (x, y - 12))
            if all(pixel(px, py) == 0 for px, py in arms):
                return x, y
        return None
