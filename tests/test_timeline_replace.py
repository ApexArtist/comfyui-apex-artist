"""A clip placed where one already starts on the same track replaces it (re-render of a storyboard slot)."""
import importlib, sys, types, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1]))
package = types.ModuleType("apex_timeline_replace_tests"); package.__path__ = [str(ROOT)]; sys.modules[package.__name__] = package
timeline = importlib.import_module("apex_timeline_replace_tests.apex_timeline")


class ReplaceAtSlot(unittest.TestCase):
    def project(self):
        return {"fps": 24.0, "bin": [], "tracks": [{"index": 1, "clips": [
            {"id": "a", "asset_id": "old", "start": 3.0, "duration": 3.0, "link_id": "a"},
            {"id": "b", "asset_id": "keep", "start": 6.0, "duration": 3.0}]}],
            "audio_tracks": [{"index": 2, "clips": [{"id": "a-audio", "link_id": "a", "start": 3.0}]}]}

    def test_replaces_clip_starting_in_the_same_frame_and_bins_old_take(self):
        project = self.project()
        timeline.TimelineStore.replace_at(project, project["tracks"][0], 3.01)
        self.assertEqual([c["id"] for c in project["tracks"][0]["clips"]], ["b"])
        self.assertEqual(project["bin"], ["old"])
        self.assertEqual(project["audio_tracks"][0]["clips"], [])

    def test_other_starts_are_left_alone(self):
        project = self.project()
        timeline.TimelineStore.replace_at(project, project["tracks"][0], 4.5)
        self.assertEqual([c["id"] for c in project["tracks"][0]["clips"]], ["a", "b"])
        self.assertEqual(project["bin"], [])


if __name__ == "__main__":
    unittest.main()
