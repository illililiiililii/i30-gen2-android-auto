"""Watch one headless GD13MY test on Windows without touching desktop processes."""

import argparse
import ctypes
from ctypes import wintypes
from datetime import datetime
import json
import os
from pathlib import Path
from time import monotonic, sleep, time

import psutil


class Performance(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD)] + [
        (name, ctypes.c_size_t) for name in (
            'committed', 'limit', 'peak', 'physical', 'available', 'cache',
            'kernel', 'paged', 'nonpaged', 'page_size')
    ] + [(name, wintypes.DWORD) for name in ('handles', 'processes', 'threads')]


def host_commit():
    info = Performance()
    info.size = ctypes.sizeof(info)
    if not ctypes.windll.psapi.GetPerformanceInfo(ctypes.byref(info), info.size):
        raise ctypes.WinError()
    return info.committed / info.limit


def argument(command, flag):
    return command[command.index(flag) + 1]


def watch(target, output, timeout):
    path = output / 'host-watch.jsonl'
    drives = {output.drive, os.environ.get('SystemDrive', 'C:')}

    def record(event, **values):
        with path.open('a', encoding='utf-8') as stream:
            print(json.dumps(dict(timestamp=datetime.now().astimezone().isoformat(), event=event, **values)),
                  file=stream)

    priority = psutil.BELOW_NORMAL_PRIORITY_CLASS
    target.nice(priority)
    record('watch_started', pid=target.pid, priority=priority, timeout=timeout)
    psutil.cpu_percent()
    severe_samples = 0
    last_disk = psutil.disk_io_counters()
    last_clock = monotonic()
    try:
        while target.is_running():
            sleep(15)
            if not target.is_running():
                break
            now = monotonic()
            sample_gap = now - last_clock
            cpu = psutil.cpu_percent()
            available_mib = psutil.virtual_memory().available // 2**20
            commit = host_commit()
            free_mib = {drive: psutil.disk_usage(drive + '/').free // 2**20 for drive in sorted(drives)}
            free = min(free_mib.values())
            disk = psutil.disk_io_counters()
            memory = target.memory_info()
            pressure = available_mib < 1536 or commit >= 0.90 or free < 2048 or cpu >= 90 or sample_gap > 22
            new_priority = psutil.IDLE_PRIORITY_CLASS if pressure else psutil.BELOW_NORMAL_PRIORITY_CLASS
            if new_priority != priority:
                target.nice(new_priority)
                priority = new_priority
            severe = available_mib < 768 or commit >= 0.97 or free < 896
            severe_samples = severe_samples + 1 if severe else 0
            elapsed = time() - target.create_time()
            disk_mib_s = ((disk.read_bytes + disk.write_bytes) -
                          (last_disk.read_bytes + last_disk.write_bytes)) / sample_gap / 2**20
            record('sample', cpu_percent=cpu, available_mib=available_mib,
                   commit_percent=round(commit * 100, 1), rss_mib=round(memory.rss / 2**20),
                   private_mib=round(memory.private / 2**20), handles=target.num_handles(),
                   priority=priority, disk_io_mib_s=round(disk_mib_s, 1), free_mib=free_mib,
                   sample_gap_seconds=round(sample_gap, 2), severe_samples=severe_samples)
            last_clock, last_disk = now, disk
            if elapsed >= timeout or severe_samples >= 4:
                record('stopping_owned_bench', reason='time_limit' if elapsed >= timeout else 'sustained_host_pressure')
                target.terminate()
                target.wait(timeout=10)
                break
    except (psutil.NoSuchProcess, psutil.ZombieProcess):
        pass
    finally:
        record('watch_stopped', target_running=target.is_running())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pid', type=int, help='Python child running a supported GD13MY bench')
    parser.add_argument('output', type=Path, help='Existing output directory of the same test')
    parser.add_argument('--timeout', type=int, help='Maximum process age; defaults to the test timeout plus 120 seconds')
    args = parser.parse_args()
    target, output = psutil.Process(args.pid), args.output.resolve(strict=True)
    command = target.cmdline()
    try:
        script = (Path(target.cwd()) / command[1]).resolve()
        if script.parent != Path(__file__).resolve().parent:
            raise ValueError('Unknown bench script directory')
        if script.name == 'verify_gd13my_virtual_phone.py':
            expected = (Path(target.cwd()) / argument(command, '--output')).resolve()
        elif script.name == 'verify_gd13my_oem_media.py':
            expected = (Path(target.cwd()) / argument(command, '--frame')).resolve().parent
        else:
            raise ValueError('Unknown bench script')
        seconds = int(argument(command, '--seconds'))
        if seconds < 1:
            raise ValueError('Invalid bench timeout')
    except (ValueError, IndexError):
        parser.error('The target needs a supported bench script, matching output and explicit --seconds')
    if target.name().casefold() != 'python.exe' or expected != output:
        parser.error('PID and output must identify the same GD13MY bench')
    if args.timeout is not None and args.timeout < 1:
        parser.error('--timeout must be positive')
    watch(target, output, args.timeout or seconds + 120)


if __name__ == '__main__':
    main()
