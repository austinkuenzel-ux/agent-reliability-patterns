# Agent Reliability Patterns: Verify, Don't Trust Silence

A small, self-contained example extracted from patterns I use in production agent
systems built for clients at Tradegent. This isn't client code, it's a generic
rebuild of two reliability lessons that came from real production incidents.

## The problem this solves

Agents that poll external channels (Slack, email, a business system, a queue)
have a dangerous failure mode: **an empty result and a broken connection look
identical** unless you explicitly check for the difference.

I hit this in production. An early version of a monitoring agent went quiet
during an outage. From the outside, "nothing happening" and "silently
disconnected" produced the exact same signal: no new events. The agent had no
way to tell the difference, so neither did anyone watching it.

## Pattern 1: `channel_monitor.py`

Never trust an empty poll result on its own. Every poll cycle actively verifies
the channel is reachable (a lightweight heartbeat/ping) *before* it's allowed to
report "no activity." If the heartbeat fails, the agent raises a distinct
`ChannelUnreachable` state instead of silently reporting zero events, so a
disconnected channel and a quiet one are never confused.

## Pattern 2: `snapshot_recovery.py`

A separate incident: killing a stuck agent process (`SIGTERM` / hard restart)
corrupted in-flight state, because the process had no chance to flush a
consistent snapshot before dying. The fix is snapshot-based recovery, the agent
periodically writes a known-good state snapshot, and recovery always restores
from the last snapshot rather than resuming a process mid-write. A hard kill
can never leave the system in a half-written state.

## Running the tests

```bash
python3 -m unittest test_channel_monitor.py -v
python3 -m unittest test_snapshot_recovery.py -v
```

The tests specifically simulate the two failure modes described above (a
silently disconnected channel, and a hard-killed process mid-write) to show the
patterns actually catch what they claim to catch, not just pass on the happy
path.

## Why this is here

I use Claude Code and Cursor daily as my primary build tools. The architecture
decisions, the failure modes considered, and the reasoning behind each design
choice are mine, the incidents that motivated them were real production
outages on systems I own end-to-end, solo, with no team to hand a broken agent
off to.
