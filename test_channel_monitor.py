import unittest
from channel_monitor import ChannelMonitor, ChannelState, ChannelUnreachable


class TestChannelMonitor(unittest.TestCase):
    def test_reports_events_when_channel_healthy(self):
        monitor = ChannelMonitor(
            fetch_events=lambda: [{"id": 1}, {"id": 2}],
            heartbeat=lambda: True,
        )
        result = monitor.poll()
        self.assertEqual(result.state, ChannelState.OK_WITH_EVENTS)
        self.assertEqual(len(result.events), 2)

    def test_distinguishes_quiet_channel_from_no_events(self):
        """A healthy channel with nothing new should report OK_NO_EVENTS,
        not be indistinguishable from an unreachable one."""
        monitor = ChannelMonitor(
            fetch_events=lambda: [],
            heartbeat=lambda: True,
        )
        result = monitor.poll()
        self.assertEqual(result.state, ChannelState.OK_NO_EVENTS)

    def test_does_not_report_empty_events_when_channel_is_down(self):
        """This is the core bug this pattern fixes: a disconnected
        channel must never be reported as 'zero events'."""
        monitor = ChannelMonitor(
            fetch_events=lambda: [],
            heartbeat=lambda: False,
            max_heartbeat_failures=3,
        )
        result = monitor.poll()
        self.assertEqual(result.state, ChannelState.UNREACHABLE)
        self.assertNotEqual(result.state, ChannelState.OK_NO_EVENTS)

    def test_raises_after_repeated_heartbeat_failures(self):
        """After enough consecutive failures, refuse to keep silently
        reporting UNREACHABLE, force it to surface as an error."""
        monitor = ChannelMonitor(
            fetch_events=lambda: [],
            heartbeat=lambda: False,
            max_heartbeat_failures=3,
        )
        monitor.poll()
        monitor.poll()
        with self.assertRaises(ChannelUnreachable):
            monitor.poll()

    def test_recovers_after_transient_failure(self):
        """A heartbeat that fails once and then recovers should reset
        the failure count, not accumulate toward a false alarm."""
        calls = {"count": 0}

        def flaky_heartbeat():
            calls["count"] += 1
            return calls["count"] != 1  # fails only on the first call

        monitor = ChannelMonitor(
            fetch_events=lambda: [{"id": 1}],
            heartbeat=flaky_heartbeat,
            max_heartbeat_failures=3,
        )
        first = monitor.poll()
        self.assertEqual(first.state, ChannelState.UNREACHABLE)

        second = monitor.poll()
        self.assertEqual(second.state, ChannelState.OK_WITH_EVENTS)
        self.assertEqual(monitor._consecutive_failures, 0)

    def test_recovers_after_two_transient_failures(self):
        """A heartbeat that fails twice and then recovers should reset
        the failure count, not accumulate toward a false alarm."""
        calls = {"count": 0}

        def flaky_heartbeat():
            calls["count"] += 1
            return calls["count"] > 2  # fails on the first two calls

        monitor = ChannelMonitor(
            fetch_events=lambda: [{"id": 1}],
            heartbeat=flaky_heartbeat,
            max_heartbeat_failures=3,
        )
        first = monitor.poll()
        self.assertEqual(first.state, ChannelState.UNREACHABLE)

        second = monitor.poll()
        self.assertEqual(second.state, ChannelState.UNREACHABLE)

        third = monitor.poll()
        self.assertEqual(third.state, ChannelState.OK_WITH_EVENTS)
        self.assertEqual(monitor._consecutive_failures, 0)


if __name__ == "__main__":
    unittest.main()
