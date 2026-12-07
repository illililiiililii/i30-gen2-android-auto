"""Summarize a copy of the bounded WinCE Android Auto field log on the PC."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re


LOG_LIMIT = 128 * 1024
UNAVAILABLE = 2**32 - 1
RECORD = re.compile(rb'([0-9]{1,10}) ([a-z0-9_]{1,96}) ([0-9]{1,10}) ([0-9]{1,10})')
SAMPLE_EVENTS = ('perf_ms_frames', 'decode_calls_ms', 'display_dropped_suppressed',
                 'system_busy_ms_ram_free', 'ram_total_va_free')


def summarize(blob):
    if len(blob) > LOG_LIMIT:
        raise ValueError('Expected one field log up to 128 KiB')
    events, details = Counter(), Counter()
    batch, invalid, incomplete, resets = [], 0, 0, 0
    previous_tick = None
    samples = elapsed = frames = calls = decode_ms = dropped = suppressed = busy = cpu_ms = 0
    min_ram = min_va = None

    for line in blob.splitlines(keepends=True):
        # The guest emits LF-terminated records. A torn final write can still
        # look numeric while containing only a prefix of its last parameter.
        match = RECORD.fullmatch(line.rstrip(b'\r\n')) if line.endswith(b'\n') else None
        if match:
            tick, a, b = (int(match[index]) for index in (1, 3, 4))
        if not match or max(tick, a, b) > UNAVAILABLE:
            invalid += 1
            if batch:
                incomplete += 1
                batch.clear()
            continue

        event = match[2].decode('ascii')
        if previous_tick is not None and tick < previous_tick:
            resets += 1
        previous_tick = tick
        events[event] += 1
        if event.startswith(('usb_', 'route_', 'dsp_')) or event in ('aa_audio_focus', 'projection_exit'):
            details[(event, a, b)] += 1

        if event == SAMPLE_EVENTS[len(batch)]:
            batch.append((a, b))
        else:
            if batch:
                incomplete += 1
            batch = [(a, b)] if event == SAMPLE_EVENTS[0] else []
        if len(batch) != len(SAMPLE_EVENTS):
            continue

        (duration, pictures), (decodes, cost), (lost, hidden), (active, ram), (_, va) = batch
        samples += 1
        elapsed += duration
        frames += pictures
        calls += decodes
        decode_ms += cost
        dropped += lost
        suppressed += hidden
        if active != UNAVAILABLE and active <= duration:
            busy += active
            cpu_ms += duration
        min_ram = ram if min_ram is None else min(ram, min_ram)
        min_va = va if min_va is None else min(va, min_va)
        batch.clear()

    return {'bytes': len(blob), 'malformed_lines': invalid, 'incomplete_samples': incomplete + int(bool(batch)),
            'guest_tick_decreases': resets, 'complete_samples': samples,
            'elapsed_guest_ms': elapsed, 'frames_presented': frames,
            'fps': round(frames * 1000 / elapsed, 3) if elapsed else None,
            'decode_calls': calls, 'decode_ms_per_call': round(decode_ms / calls, 3) if calls else None,
            'render_dropped': dropped, 'render_suppressed': suppressed,
            'system_cpu_busy_percent': round(busy * 100 / cpu_ms, 2) if cpu_ms else None,
            'min_available_physical_bytes': min_ram, 'min_available_virtual_bytes': min_va,
            'events': dict(sorted(events.items())),
            'event_parameters': [{'event': event, 'a': a, 'b': b, 'count': count}
                                 for (event, a, b), count in sorted(details.items())]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    args = parser.parse_args()
    try:
        with args.log.open('rb') as stream:
            summary = summarize(stream.read(LOG_LIMIT + 1))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
