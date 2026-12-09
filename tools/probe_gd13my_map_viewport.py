"""Build a hash-locked .061 APP for isolated GLES viewport measurements."""
import argparse
from pathlib import Path
from hashlib import sha256

import pefile
from probe_gd13my_native_layout import SEALED
from retheme_gd13my_gcf import ARCHIVE_NAMES, NAVI_EXE, app_files, repack, validate_output_scope


def viewport_probe(data, *, live_map=False):
    pe = pefile.PE(data=data)
    patched = bytearray(data)
    if live_map:
        # This caller was observed on the guest LCD run (return PC 0x17de6c).
        # Limit width before the OEM projection computes its aspect ratio.
        offset = pe.get_offset_from_rva(0x17ddfc - pe.OPTIONAL_HEADER.ImageBase)
        if data[offset-4:offset+8] != bytes.fromhex('0360b0e10270a0e10180a0e1'):
            raise ValueError('Unexpected live map viewport argument handling')
        patched[offset:offset+4] = bytes.fromhex('197ea0e3')  # mov r7, #400
        return bytes(patched)
    # Two stock direct glViewport(0, 0, 800, 480) calls. Keep the third,
    # parameterized call, projection, GLES surface and touch system intact.
    for address in (0x145198, 0x168750):
        offset = pe.get_offset_from_rva(address - pe.OPTIONAL_HEADER.ImageBase)
        words = data[offset-4:offset+12]
        if words != bytes.fromhex('1e3ea0e3322ea0e30010a0e30000a0e3'):
            raise ValueError(f'Unexpected stock viewport call at {address:#x}: {words.hex()}')
        patched[offset:offset+4] = bytes.fromhex('022ca0e3') # mov r2, #512
    return bytes(patched)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--live-map', action='store_true', help='Test 400px at the observed map call site')
    args = parser.parse_args()
    target = validate_output_scope(args.output)
    parts = tuple((args.baseline / n).read_bytes() for n in ARCHIVE_NAMES)
    if tuple(sha256(p).hexdigest() for p in parts) != SEALED:
        raise ValueError('Expected the local 0e72c4f APP')
    files = dict(app_files(*parts))
    pkg = repack(*parts, {NAVI_EXE: viewport_probe(files[NAVI_EXE], live_map=args.live_map)})
    target.mkdir(parents=True, exist_ok=False)
    for name, data in zip(ARCHIVE_NAMES, pkg, strict=True):
        (target / name).write_bytes(data)
