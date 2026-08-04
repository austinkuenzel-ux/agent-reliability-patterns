"""
snapshot_recovery.py

Reliability pattern: recover from the last known-good snapshot, never
resume a process that was killed mid-write.

Killing a stuck agent process outright (SIGTERM, hard restart) can corrupt
in-flight state if the process was in the middle of writing when it died.
The fix: state is only ever written atomically as a complete snapshot, and
recovery always restores from the most recent complete snapshot rather than
trying to resume wherever the process happened to stop.
"""

import json
import os
import tempfile
from dataclasses import dataclass, asdict
from typing import Optional


@dataclass
class AgentState:
    version: int
    last_processed_id: Optional[str]
    checkpoint_time: float


class SnapshotStore:
    """
    Writes agent state as atomic snapshots and restores from the last
    complete one. A snapshot is never partially visible: it's written to a
    temp file and atomically renamed into place, so a process killed
    mid-write leaves the previous snapshot untouched rather than a
    half-written file.
    """

    def __init__(self, snapshot_path: str):
        self._snapshot_path = snapshot_path

    def save(self, state: AgentState) -> None:
        directory = os.path.dirname(self._snapshot_path) or "."
        fd, temp_path = tempfile.mkstemp(dir=directory, prefix=".snapshot-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(asdict(state), f)
                f.flush()
                os.fsync(f.fileno())
            # Atomic on POSIX: this can never leave a half-written file
            # at the destination path, even if the process dies here.
            os.replace(temp_path, self._snapshot_path)
        except Exception:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            raise

    def load(self) -> Optional[AgentState]:
        """Restore the last complete snapshot. Returns None if no
        snapshot exists yet (first run), never a partially-read one."""
        if not os.path.exists(self._snapshot_path):
            return None
        with open(self._snapshot_path, "r") as f:
            data = json.load(f)
        return AgentState(**data)

    def recover_or_init(self, initial_state: AgentState) -> AgentState:
        """Entry point after a restart: always restore from the last
        good snapshot, or start clean if none exists. Never trusts
        whatever in-memory state the previous process might have had."""
        restored = self.load()
        return restored if restored is not None else initial_state
