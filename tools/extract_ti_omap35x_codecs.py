"""Read the TI OMAP35x InstallJammer wrappers and extract their codec TARs offline."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import tarfile
import zlib


RECORD_SIZE = 256
MAX_MEMBER = 64 * 1024 * 1024


def field(data):
    return data.split(b"\0", 1)[0]


def read_payload(data, stem):
    footer = len(data) - RECORD_SIZE
    marker = re.fullmatch(rb"CRAP0([0-9]+)", field(data[footer:]))
    if not marker:
        raise ValueError("Expected an InstallJammer CRAP0 footer")

    start = footer
    records = {}
    while start >= RECORD_SIZE and data[start - RECORD_SIZE:start - RECORD_SIZE + 4] == b"FILE":
        start -= RECORD_SIZE
        row = data[start:start + RECORD_SIZE]
        name = field(row[6:134])
        records.setdefault(name, []).append(row)
    if len(records.get(b"main.tcl", [])) != 1:
        raise ValueError("Invalid InstallJammer table boundary")

    def inflate(row):
        size = int(field(row[134:146]))
        packed = int(field(row[146:158]))
        offset = int(field(row[172:]))
        if row[4:6] != b"ZL" or not (0 < size <= MAX_MEMBER and 0 < offset < start and 0 < packed <= start - offset):
            raise ValueError("Unsupported compressed member")
        decoder = zlib.decompressobj(-zlib.MAX_WBITS)
        result = decoder.decompress(data[offset:offset + packed], size + 1)
        if len(result) != size or not decoder.eof or decoder.unused_data:
            raise ValueError("Compressed member length mismatch")
        return result

    # The Tcl script is metadata only. Match the literal declaration for this TAR.
    script = inflate(records[b"main.tcl"][0])
    pattern = rb"^File ::([0-9A-F-]{36}) -name " + re.escape(stem.encode("ascii")) + rb"\.tar "
    matches = re.findall(pattern, script, re.MULTILINE)
    if len(matches) != 1 or len(records.get(matches[0], [])) != 1:
        raise ValueError("Expected one codec TAR declaration")
    row = records[matches[0]][0]
    payload = inflate(row)
    info = {"table_offset": start, "footer_offset": footer, "records": (footer - start) // RECORD_SIZE,
            "payload_id": matches[0].decode(), "payload_offset": int(field(row[172:])),
            "tar_size": len(payload), "tar_sha256": hashlib.sha256(payload).hexdigest()}
    if data.startswith(b"\x7fELF\x01\x01\x01"):
        _, machine, _, entry, phoff, shoff, _, _, phsize, phnum, _, shnum, _ = struct.unpack_from(
            "<HHIIIIIHHHHHH", data, 16
        )
        keys = ("type", "offset", "vaddr", "paddr", "filesz", "memsz", "flags", "align")
        info["elf32"] = {"machine": machine, "entry": entry, "shoff": shoff, "shnum": shnum,
                         "program_headers": [
                             dict(zip(keys, struct.unpack_from("<8I", data, phoff + i * phsize)))
                             for i in range(phnum)
                         ]}
    return payload, info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installer", type=Path)
    parser.add_argument("output", type=Path, help="New directory for extracted regular files")
    args = parser.parse_args()
    data = args.installer.read_bytes()
    stem = args.installer.stem
    payload, info = read_payload(data, stem)
    info["installer_sha256"] = hashlib.sha256(data).hexdigest()
    with tarfile.open(fileobj=io.BytesIO(payload), mode="r:") as archive:
        files = {}
        seen_paths = set()
        for member in archive:
            parts = member.name.split("/")
            if parts[0] != stem or any(
                not re.fullmatch(r"[A-Za-z0-9_.()+ -]+", part)
                or part in {".", ".."} or part.endswith((".", " "))
                or re.fullmatch(r"(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", part.split(".")[0].rstrip()) for part in parts
            ):
                raise ValueError(f"Unsupported TAR path: {member.name}")
            if member.isdir():
                continue
            key = member.name.casefold()
            if not member.isfile() or key in seen_paths or not 0 <= member.size <= len(payload):
                raise ValueError(f"Unsupported TAR entry: {member.name}")
            seen_paths.add(key)
            files[member.name] = archive.extractfile(member).read()
    args.output.mkdir(parents=True, exist_ok=False)
    for name, content in files.items():
        target = args.output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    info["files"] = {name: {"size": len(content), "sha256": hashlib.sha256(content).hexdigest()}
                     for name, content in sorted(files.items())}
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
