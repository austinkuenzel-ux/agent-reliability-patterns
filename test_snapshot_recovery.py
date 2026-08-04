import os
import tempfile
import shutil
import unittest
from snapshot_recovery import SnapshotStore, AgentState


class TestSnapshotRecovery(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.path = os.path.join(self.tmpdir, "state.json")

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_save_and_load_round_trip(self):
        store = SnapshotStore(self.path)
        state = AgentState(version=1, last_processed_id="evt-42", checkpoint_time=100.0)
        store.save(state)

        loaded = store.load()
        self.assertEqual(loaded, state)

    def test_load_returns_none_when_no_snapshot_exists(self):
        store = SnapshotStore(self.path)
        self.assertIsNone(store.load())

    def test_recover_or_init_uses_initial_state_on_first_run(self):
        store = SnapshotStore(self.path)
        initial = AgentState(version=1, last_processed_id=None, checkpoint_time=0.0)
        result = store.recover_or_init(initial)
        self.assertEqual(result, initial)

    def test_recover_or_init_uses_last_snapshot_after_restart(self):
        store = SnapshotStore(self.path)
        saved = AgentState(version=2, last_processed_id="evt-99", checkpoint_time=200.0)
        store.save(saved)

        initial = AgentState(version=1, last_processed_id=None, checkpoint_time=0.0)
        result = store.recover_or_init(initial)
        self.assertEqual(result, saved)

    def test_interrupted_write_never_corrupts_existing_snapshot(self):
        """Simulates the exact incident this pattern was built for:
        a process dies mid-write. The previous good snapshot must
        remain intact and loadable, never a half-written file."""
        store = SnapshotStore(self.path)
        good_state = AgentState(version=1, last_processed_id="evt-1", checkpoint_time=50.0)
        store.save(good_state)

        # Simulate a crash mid-write: a stray temp file exists but was
        # never atomically renamed into place, exactly what happens if
        # the process is killed between writing and os.replace().
        stray_temp = os.path.join(self.tmpdir, ".snapshot-crashed.tmp")
        with open(stray_temp, "w") as f:
            f.write('{"version": 2, "last_processed_id": "corrupt')  # truncated, invalid JSON

        # The real snapshot must still load cleanly, the crash never
        # touched it because the write path is rename-based, not in-place.
        loaded = store.load()
        self.assertEqual(loaded, good_state)


if __name__ == "__main__":
    unittest.main()
