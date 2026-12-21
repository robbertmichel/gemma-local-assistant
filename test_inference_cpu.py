"""CPU tick conversion must agree with the operating system CPU clock."""

import os
import sys
import time
import unittest

from benchmarks.inference_runtime import footprint


@unittest.skipUnless(sys.platform == 'darwin', 'macOS process accounting')
class NativeCpuTimeTest(unittest.TestCase):
    def test_native_counter_delta_matches_process_cpu_clock(self):
        before=footprint(os.getpid());start=time.process_time()
        while time.process_time()-start<.08:
            pass
        expected=time.process_time()-start
        after=footprint(os.getpid())
        actual=sum(after[key]-before[key] for key in ('user_cpu_seconds','system_cpu_seconds'))
        self.assertAlmostEqual(actual,expected,delta=expected*.1+.002)
        self.assertGreater(after['rss_bytes'],0)
        self.assertGreater(after['charged_bytes'],0)

    def test_missing_process_is_not_reported_as_zero_cpu(self):
        self.assertEqual(footprint(-1),{})
