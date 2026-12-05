"""Compare aligned, relocation-free C6000 COFF2 code windows against GD13MY .061."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import struct

import pefile

from inspect_gd13my_dsp import inventory


WINDOW = 32


def coff_code(archive):
    if not archive.startswith(b"!<arch>\n"):
        raise ValueError("Expected an ar archive")
    pos = 8
    while pos < len(archive):
        header = archive[pos:pos + 60]
        if len(header) != 60 or header[-2:] != b"`\n":
            raise ValueError("Invalid ar member header")
        size = int(header[48:58])
        obj = archive[pos + 60:pos + 60 + size]
        if len(obj) != size:
            raise ValueError("Truncated ar member")
        pos += 60 + size + (size % 2)
        if not obj.startswith(b"\xc2\x00"):
            continue
        _, count, _, symoff, nsyms, optional, _, target = struct.unpack_from("<HHIIIHHH", obj)
        if target != 0x99:
            raise ValueError("Expected a TI C6000 COFF2 object")
        strings = symoff + 18 * nsyms

        def name(raw):
            if raw[:4] == bytes(4):
                offset = strings + int.from_bytes(raw[4:], "little")
                return obj[offset:obj.index(b"\0", offset)].decode("ascii")
            return raw.rstrip(b"\0").decode("ascii")

        symbols = defaultdict(list)
        i = 0
        while i < nsyms:
            raw, value, section, _, storage, aux = struct.unpack_from("<8sIhHBB", obj, symoff + 18 * i)
            if section > 0 and storage in (2, 3):
                symbols[section].append((value, name(raw)))
            i += 1 + aux
        for i in range(count):
            raw, _, va, size, offset, reloc, _, nreloc, _, flags, _, _ = struct.unpack_from(
                "<8s9I2H", obj, 22 + optional + 48 * i
            )
            if not flags & 0x20 or not size:
                continue
            if offset + size > len(obj) or reloc + nreloc * 12 > len(obj):
                raise ValueError("Truncated COFF section")
            relocated = {struct.unpack_from("<I", obj, reloc + 12 * j)[0] - va for j in range(nreloc)}
            if any(r < 0 or r >= size for r in relocated):
                raise ValueError("Relocation outside the COFF section")
            yield name(raw), va, obj[offset:offset + size], relocated, sorted(symbols[i + 1])


def bridge_segments(image):
    pe = pefile.PE(data=image, fast_load=True)
    base = pe.OPTIONAL_HEADER.ImageBase
    for row in inventory(image)["segments"]:
        yield int(row["destination"], 16), pe.get_data(
            int(row["source_va"], 16) - base, row["size_bytes"]
        )


def unique_windows(image):
    stock = {}
    for address, data in bridge_segments(image):
        for offset in range(0, len(data) - WINDOW + 1, 4):
            block = data[offset:offset + WINDOW]
            stock[block] = None if block in stock else address + offset
    return stock


def compare(path, stock):
    archive = path.read_bytes()
    sections = []
    for name, va, code, relocated, symbols in coff_code(archive):
        candidates = defaultdict(list)
        eligible = 0
        relocated_words = {offset & ~3 for offset in relocated}
        for offset in range(0, len(code) - WINDOW + 1, 4):
            if any(word in relocated_words for word in range(offset, offset + WINDOW, 4)):
                continue
            block = code[offset:offset + WINDOW]
            if len(set(block)) < 12:
                continue
            eligible += 1
            hit = stock.get(block)
            if hit is not None:
                candidates[hit - va - offset].append(offset)
        mappings = []
        for delta, offsets in sorted(candidates.items(), key=lambda item: (-len(item[1]), item[0])):
            runs = []
            for offset in offsets:
                limit = offset + WINDOW
                if runs and offset <= runs[-1][1]:
                    runs[-1][1] = limit
                else:
                    runs.append([offset, limit])
            labeled = []
            for lo, hi in runs:
                nearby = [(v, s) for v, s in symbols if va + lo <= v < va + hi]
                labeled.append({"coff_va": hex(va + lo), "dsp_va": hex(va + lo + delta),
                                "bytes": hi - lo, "symbols_in_run": nearby})
            mappings.append({"delta": hex(delta), "windows": len(offsets), "runs": labeled})
        sections.append({"section": name, "coff_va": hex(va), "bytes": len(code),
                         "eligible_windows": eligible, "mappings": mappings})
    if not sections:
        raise ValueError("No C6000 code sections found")
    return {"library": path.name, "sha256": hashlib.sha256(archive).hexdigest(), "sections": sections}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bridge", type=Path)
    parser.add_argument("libraries", type=Path, nargs="+")
    args = parser.parse_args()
    stock = unique_windows(args.bridge.read_bytes())
    print(json.dumps([compare(path, stock) for path in args.libraries], indent=2))


if __name__ == "__main__":
    main()
