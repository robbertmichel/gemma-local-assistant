"""Elapsed-time identity, malformed counters and contradictory clock evidence."""

import copy
import unittest

from benchmarks.clock_probe import elapsed, reconcile


class ClockProbeTests(unittest.TestCase):
    def setUp(self):
        self.before = dict(active_ns=0, realtime_ns=0, native_clock_ns=0)
        self.after = dict(active_ns=10**9, realtime_ns=10**9, native_clock_ns=10**9)

    def test_equal_rates_and_zero_boundary_preserve_inputs(self):
        saved = copy.deepcopy((self.before, self.after))
        interval = elapsed(self.before, self.after)
        self.assertEqual(interval['active_ms'], 1000)
        self.assertTrue(reconcile(interval, 1000)['calendar_wait_qualified'])
        self.assertEqual((self.before, self.after), saved)
        self.assertTrue(reconcile(elapsed(self.before, self.before), 0)['calendar_wait_qualified'])

    def test_suspend_or_realtime_jump_blocks_calendar_claim(self):
        for field in ('native_clock_ns', 'realtime_ns'):
            after = dict(self.after, **{field: 2*10**9})
            self.assertFalse(reconcile(elapsed(self.before, after), 1000)['calendar_wait_qualified'])

    def test_missing_extra_bool_negative_float_huge_and_backward_counters(self):
        invalid = [None, [], {}, dict(self.after, extra=0)]
        for field in self.after:
            invalid += [dict(self.after, **{field: value})
                        for value in (True, -1, 1.0, 2**63, 10**1000)]
        for row in invalid:
            with self.subTest(row_type=type(row)), self.assertRaises(ValueError):
                elapsed(self.before, row)
        with self.assertRaises(ValueError): elapsed(self.after, self.before)

    def test_bad_native_durations_and_inconsistent_intervals(self):
        interval = elapsed(self.before, self.after)
        for native in (True, None, '1000', -1, float('nan'), float('inf'), 10**1000):
            with self.subTest(native_type=type(native)), self.assertRaises(ValueError):
                reconcile(interval, native)
        for row in ({}, dict(interval, extra=0), dict(interval, active_ms=True),
                    dict(interval, native_minus_active_ms=300)):
            with self.assertRaises(ValueError): reconcile(row, 1000)


    # Local Gemma proposal 3; host executes and validates the repaired method.
    def test_server_duration_unqualified(self):
        before = {"active_ns": 0, "realtime_ns": 0, "native_clock_ns": 0}
        after = {"active_ns": 1000000000, "realtime_ns": 1000000000, "native_clock_ns": 1000000000}
        interval = elapsed(before, after)
        result = reconcile(interval, 2000)
        self.assertFalse(result["calendar_wait_qualified"])
        self.assertFalse(result["native_fits_client_window"])


if __name__ == '__main__': unittest.main()
