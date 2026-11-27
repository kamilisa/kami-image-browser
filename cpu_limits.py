"""Conservative concurrency selection for Linux containers (cgroup v1/v2)."""
import os
from pathlib import Path


def cpu_capacity():
    limits = [float(os.cpu_count() or 1)]
    try:
        limits.append(float(len(os.sched_getaffinity(0))))
    except (AttributeError, OSError):
        pass
    # Standard container mounts, plus current cgroup and visible ancestors.
    locations = {(Path('/sys/fs/cgroup'), 'v2'),
                 (Path('/sys/fs/cgroup/cpu'), 'v1'),
                 (Path('/sys/fs/cgroup/cpu,cpuacct'), 'v1')}
    try:
        groups = Path('/proc/self/cgroup').read_text().splitlines()
        mounts = Path('/proc/self/mountinfo').read_text().splitlines()
        for line in mounts:
            left, right = line.split(' - ', 1)
            fields, fs = left.split(), right.split()
            if fs[0] not in ('cgroup', 'cgroup2'):
                continue
            kind = 'v2' if fs[0] == 'cgroup2' else 'v1'
            if kind == 'v1' and 'cpu' not in fs[2].split(','):
                continue
            base, mount_root = Path(fields[4]), Path(fields[3])
            locations.add((base, kind))
            for group in groups:
                _, controllers, group_path = group.split(':', 2)
                if (kind == 'v2' and controllers) or (kind == 'v1' and 'cpu' not in controllers.split(',')):
                    continue
                try:
                    relative = Path(group_path).relative_to(mount_root)
                    if '..' in relative.parts:
                        continue
                    current = base / relative
                    while True:
                        locations.add((current, kind))
                        if current == base:
                            break
                        current = current.parent
                except ValueError:
                    continue
    except (OSError, ValueError, IndexError):
        pass
    for directory, kind in locations:
        try:
            if kind == 'v2':
                quota, period = (directory / 'cpu.max').read_text().split()
                if quota == 'max':
                    continue
            else:
                quota = (directory / 'cpu.cfs_quota_us').read_text()
                period = (directory / 'cpu.cfs_period_us').read_text()
            quota, period = int(quota), int(period)
            if quota > 0 and period > 0:
                limits.append(quota / period)
        except (OSError, ValueError):
            continue
    return max(0.01, min(limits))


def worker_info(choice='auto'):
    capacity = cpu_capacity()
    automatic = max(1, min(4, int(capacity)))
    return dict(scan_workers=choice, cpu_capacity=round(capacity, 2),
                effective_workers=automatic if choice == 'auto' else max(1, min(8, int(choice))))
