"""
channel_monitor.py

Reliability pattern: never trust an empty poll result on its own.

An agent polling an external channel for events has a dangerous blind spot:
a channel with zero new events and a channel that has silently gone
unreachable produce the exact same observation (no new events) unless the
agent explicitly checks for the difference.

This module makes that check a required part of every poll cycle, so a
disconnected channel is never mistaken for a quiet one.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Callable, List, Optional
import time


class ChannelState(Enum):
    OK_WITH_EVENTS = "ok_with_events"
    OK_NO_EVENTS = "ok_no_events"
    UNREACHABLE = "unreachable"


class ChannelUnreachable(Exception):
    """Raised when a channel fails its heartbeat check. Distinct from
    'no events found' so callers can never confuse the two."""
    pass


@dataclass
class PollResult:
    state: ChannelState
    events: List[dict]
    checked_at: float


class ChannelMonitor:
    """
    Wraps a channel's event-fetching function with a mandatory heartbeat
    check. Callers get a PollResult with an explicit state, never a bare
    list that could mean "nothing happened" or "couldn't tell."
    """

    def __init__(
        self,
        fetch_events: Callable[[], List[dict]],
        heartbeat: Callable[[], bool],
        max_heartbeat_failures: int = 3,
    ):
        self._fetch_events = fetch_events
        self._heartbeat = heartbeat
        self._max_heartbeat_failures = max_heartbeat_failures
        self._consecutive_failures = 0

    def poll(self) -> PollResult:
        """
        Poll the channel for new events. Always verifies reachability first.
        Raises ChannelUnreachable after max_heartbeat_failures consecutive
        failed heartbeats, rather than silently returning an empty list.
        """
        if not self._heartbeat():
            self._consecutive_failures += 1
            if self._consecutive_failures >= self._max_heartbeat_failures:
                raise ChannelUnreachable(
                    f"Channel failed heartbeat {self._consecutive_failures} "
                    f"consecutive times. Refusing to report this as "
                    f"'no events' since we cannot verify that's true."
                )
            return PollResult(
                state=ChannelState.UNREACHABLE,
                events=[],
                checked_at=time.time(),
            )

        self._consecutive_failures = 0
        events = self._fetch_events()

        return PollResult(
            state=ChannelState.OK_WITH_EVENTS if events else ChannelState.OK_NO_EVENTS,
            events=events,
            checked_at=time.time(),
        )
