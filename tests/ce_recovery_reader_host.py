"""Integration test with the local read-only 57-file rescue tree and host-reader.exe."""
import argparse
from pathlib import Path
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reader', type=Path)
    parser.add_argument('tree', type=Path)
    parser.add_argument('--manual-inventory', action='store_true')
    args = parser.parse_args()
    for fault, name, expected in [
        (1, 'header corruption', 4),
        (2, 'payload corruption', 4),
        (3, 'missing header', 3),
        (4, 'ReadFile failure', 4),
        (5, 'wrong unit model', 1),
        (6, 'payload changed on second read', 5),
        (0, 'complete reference tree', 10 if args.manual_inventory else 0),
    ]:
        model = args.tree / ('GD14MY/model.bin' if fault == 5 else 'model.bin')
        if args.manual_inventory:
            if fault == 5:
                continue
            model = args.tree / 'missing-unit-model.bin'
        result = subprocess.run([args.reader.resolve(), args.tree.resolve(), model.resolve(), str(fault)],
                                timeout=600, capture_output=True, text=True)
        if result.returncode != expected:
            raise SystemExit(f'{name}: expected {expected}, got {result.returncode}: {result.stderr}')
        print(f'{name}: {result.returncode}, {result.stdout.strip()}', flush=True)


if __name__ == '__main__':
    main()
