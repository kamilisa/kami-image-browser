import sys
sys.path.insert(0, '/app')
import unittest
from unittest.mock import patch
from pathlib import Path
import cpu_limits


class CPUDetection(unittest.TestCase):
    def info(self, files, affinity=8):
        def read(path, *args, **kwargs):
            if str(path) not in files:
                raise FileNotFoundError(str(path))
            return files[str(path)]
        with patch.object(cpu_limits.os,'cpu_count',return_value=16), patch.object(cpu_limits.os,'sched_getaffinity',return_value=set(range(affinity))), patch.object(Path,'read_text',read):
            return cpu_limits.worker_info()

    def test_limits(self):
        self.assertEqual(self.info({})['effective_workers'],4)
        self.assertEqual(self.info({},1)['effective_workers'],1)
        self.assertEqual(self.info({'/sys/fs/cgroup/cpu.max':'200000 100000'})['effective_workers'],2)
        self.assertEqual(self.info({'/sys/fs/cgroup/cpu.max':'50000 100000'})['effective_workers'],1)
        self.assertEqual(self.info({'/sys/fs/cgroup/cpu/cpu.cfs_quota_us':'100000','/sys/fs/cgroup/cpu/cpu.cfs_period_us':'100000'})['effective_workers'],1)
        self.assertEqual(self.info({'/sys/fs/cgroup/cpu.max':'max 100000'})['effective_workers'],4)

    def test_ancestor_quota(self):
        files={'/proc/self/cgroup':'0::/parent/child', '/proc/self/mountinfo':'1 0 0:1 / /sys/fs/cgroup rw - cgroup2 cgroup rw', '/sys/fs/cgroup/parent/cpu.max':'200000 100000'}
        self.assertEqual(self.info(files)['effective_workers'],2)

    def test_manual(self):
        with patch.object(cpu_limits,'cpu_capacity',return_value=2):
            self.assertEqual(cpu_limits.worker_info('6')['effective_workers'],6)

if __name__=='__main__':
    unittest.main()
