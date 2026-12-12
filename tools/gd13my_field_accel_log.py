"""Summarize the bounded WinCE AA diagnostics log without touching the device."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re

LOG_LIMIT = 128 * 1024
ROW = re.compile(rb'([0-9]{1,10}) ([a-z0-9_]+) ([0-9]{1,10}) ([0-9]{1,10})')
MODES = dict(zip(map(ord, 'SNDX'), ('GDI/software', 'NEON/software', 'DirectDraw/software', 'VID1/DSP')))
FALLBACK = {1: 'unsupported stream', 2: 'history limit', 3: 'input limit',
            4: 'missing random access', 5: 'initialization failed', 6: 'decode failed',
            7: 'state allocation failed', 8: 'return not confirmed', 9: 'presentation failed'}
DETAIL = {'vid_init_try_ok', 'vid_decode_try_ok', 'vid_fail_sw_pictures', 'vid_return_ok_unknown',
          'ddraw_submit_ok', 'ddraw_unavailable', 'presentation_samples_ms', 'presentation_max_ms'}
STAGES = {'rx_calls_bytes', 'rx_waits_ms', 'tls_chunks_ms', 'plain_copy_bytes_ms',
          'aap_messages_ms', 'video_bytes_ack_ms', 'bgra_gdi_ms', 'ddraw_copy_send_ms'}
AUDIO = {'pcm_rx_queued_bytes', 'pcm_busy_unfocused_bytes', 'mic_sent_bytes_acks'}
BASE = {'decode_calls_ms', 'display_dropped_suppressed', 'system_busy_ms_ram_free', 'ram_total_va_free'}


def _record(line):
    # A torn final record may end in a valid-looking prefix of a number.
    row = ROW.fullmatch(line.rstrip(b'\r\n')) if line.endswith(b'\n') else None
    if row and max(int(row[i]) for i in (1, 3, 4)) <= 0xffffffff:
        return row


def summarize(data):
    if len(data) > LOG_LIMIT:
        raise ValueError('Not a bounded GD13MY field log')
    windows = []
    requested = []
    cleanups = []
    fallback = Counter()
    sample = {}
    for line in data.splitlines(keepends=True):
        row = _record(line)
        if row is None:
            if BASE <= sample.keys():
                windows.append(sample)
            sample = {}
            continue
        tick, event, a, b = row.groups()
        event, a, b = event.decode('ascii'), int(a), int(b)
        if event == 'video_mode':
            requested.append(MODES.get(a, 'UNKNOWN'))
        elif event == 'projection_cleanup':
            cleanups.append({'presented_frames': a, 'last_focus': b})
        elif event == 'dsp_fallback':
            fallback[FALLBACK.get(a, f'unknown reason {a}')] += 1
        if event == 'perf_ms_frames':
            if BASE <= sample.keys():
                windows.append(sample)
            sample = {'tick': tick, 'elapsed_ms': a, 'presented_frames': b}
        elif sample.get('tick') == tick and event in BASE | DETAIL | AUDIO | STAGES:
            sample[event] = (a, b)
    if BASE <= sample.keys():
        windows.append(sample)
    elapsed = sum(row['elapsed_ms'] for row in windows)
    frames = sum(row['presented_frames'] for row in windows)
    detail = [row for row in windows if DETAIL <= row.keys()]
    results = {
        'requested_modes': requested or 'UNKNOWN',
        'audio': 'UNKNOWN',
        'guest_stage_totals': 'UNKNOWN',
        'rendered_fps': round(frames * 1000 / elapsed, 3) if elapsed else 'UNKNOWN',
        'measured_seconds': elapsed / 1000,
        'fallback_events': dict(fallback),
        'last_observed_session_cleanup': cleanups[-1] if cleanups else 'UNKNOWN',
        'system_ram_free_bytes': windows[-1]['system_busy_ms_ram_free'][1] if windows else 'UNKNOWN',
        'system_cpu_busy_percent': 'UNKNOWN',
        'accelerated_counts_and_local_delay': 'UNKNOWN',
        'dma_fence_and_physical_lcd_scanout': 'UNKNOWN',
    }
    cpu = [(row['elapsed_ms'], row['system_busy_ms_ram_free'][0]) for row in windows
           if row['elapsed_ms'] and row['system_busy_ms_ram_free'][0] <= row['elapsed_ms']]
    if cpu:
        results['system_cpu_busy_percent'] = round(100 * sum(busy for _, busy in cpu) /
                                                    sum(period for period, _ in cpu), 2)
    audio = [row for row in windows if AUDIO <= row.keys()]
    if audio:
        results['audio'] = {
            'windows': len(audio),
            'pcm_received_bytes': sum(row['pcm_rx_queued_bytes'][0] for row in audio),
            'waveout_queued_bytes': sum(row['pcm_rx_queued_bytes'][1] for row in audio),
            'waveout_busy_blocks': sum(row['pcm_busy_unfocused_bytes'][0] for row in audio),
            'pcm_unfocused_bytes': sum(row['pcm_busy_unfocused_bytes'][1] for row in audio),
            'mic_sent_bytes': sum(row['mic_sent_bytes_acks'][0] for row in audio),
            'mic_acks': sum(row['mic_sent_bytes_acks'][1] for row in audio),
        }
    stages = [row for row in windows if STAGES <= row.keys()]
    if stages:
        # receive_ms includes USB IN, wait callbacks, TLS and assembly. These
        # are nested elapsed intervals, not additive CPU measurements.
        results['guest_stage_totals'] = {
            'windows': len(stages),
            'elapsed_ms': sum(row['elapsed_ms'] for row in stages),
            **{event: [sum(row[event][i] for row in stages) for i in (0, 1)]
               for event in sorted(STAGES | {'decode_calls_ms'})},
        }
    if detail:
        sums = {event: [sum(row[event][i] for row in detail) for i in (0, 1)] for event in DETAIL}
        dec_ms = sum(row['elapsed_ms'] for row in detail)
        local_samples, local_ms = sums['presentation_samples_ms']
        results['accelerated_counts_and_local_delay'] = {
            **{key: sums[key] for key in ('vid_init_try_ok', 'vid_decode_try_ok',
                                         'vid_fail_sw_pictures', 'vid_return_ok_unknown', 'ddraw_submit_ok')},
            'ddraw_unavailable_events': sums['ddraw_unavailable'][0],
            'vid1_completed_per_second': round(sums['vid_decode_try_ok'][1] * 1000 / dec_ms, 3) if dec_ms else 'UNKNOWN',
            'local_present_mean_ms': round(local_ms / local_samples, 3) if local_samples else 'UNKNOWN',
            'local_present_max_ms': max(row['presentation_max_ms'][0] for row in detail) if local_samples else 'UNKNOWN',
            'detail_windows': len(detail),
        }
    return results


def sessions(data):
    """Split diagnostic projections. Rotation can leave an unlabelled tail."""
    if len(data) > LOG_LIMIT:
        raise ValueError('Not a bounded GD13MY field log')
    groups = []
    current = bytearray()
    started = False

    def finish(closed):
        result = summarize(bytes(current))
        result.update(start_observed=started, cleanup_observed=closed)
        groups.append(result)
        current.clear()

    for line in data.splitlines(keepends=True):
        row = _record(line)
        event = row[2] if row else None
        if event == b'video_mode':
            if current:
                finish(False)
            started = True
        if started or current or event in (b'perf_ms_frames', b'projection_cleanup'):
            current.extend(line)
        if event == b'projection_cleanup':
            finish(True)
            started = False
    if current:
        finish(False)
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('--sessions', action='store_true', help='Show each projection separately')
    args = parser.parse_args()
    with args.log.open('rb') as source:
        report = sessions if args.sessions else summarize
        print(json.dumps(report(source.read(LOG_LIMIT + 1)), indent=2))


if __name__ == '__main__':
    main()
