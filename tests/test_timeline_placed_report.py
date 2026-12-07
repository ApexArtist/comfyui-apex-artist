"""The Timeline reports clips it saved at a requested time, so a storyboard can mark them rendered right away."""
import contextlib, importlib, sys, types, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1]))
package = types.ModuleType("apex_timeline_placed_tests"); package.__path__ = [str(ROOT)]; sys.modules[package.__name__] = package
timeline = importlib.import_module("apex_timeline_placed_tests.apex_timeline")


class FakeStore:
    def __init__(self, result):
        self.result = result

    def project_id(self, name, node_id): return "p"
    def project_lock(self, project_id): return contextlib.nullcontext()
    def project_dir(self, project_id): return Path("missing-project-dir")
    def load(self, *args): return {"name": "x", "mode": "Multi", "target_duration": 0.0}
    def save(self, project): return project
    def capture_audio(self, project, audio): return False

    def capture_video(self, project, track_index, video, *args):
        return self.result


def run(store, placement_start):
    node = timeline.ApexTimelineEditor
    hidden = types.SimpleNamespace(unique_id="5", dynprompt=None, prompt={}, execution_list=None)
    with mock.patch.object(node, "hidden", hidden, create=True), \
            mock.patch.object(timeline, "get_timeline_store", return_value=store), \
            mock.patch.object(timeline, "project_summary", return_value={"duration": 0.0, "clip_count": 0}), \
            mock.patch.object(timeline, "timeline_media", return_value=(None, None, None, 24.0)), \
            mock.patch.object(timeline, "release_captured_loop_outputs"):
        return node.execute({"video_track_1": object()}, "x", "Multi", "New Results Only", 0.0, "Keep in Bin",
                            placement_start=placement_start, prepare_outputs=False)


class PlacedReport(unittest.TestCase):
    def test_reports_lane_and_requested_start_of_a_saved_clip(self):
        out = run(FakeStore(({"id": "c", "start": 12.0}, "appended")), 12.0)
        self.assertEqual(out.ui, {"apex_timeline_placed": [{"track": 1, "start": 12.0}]})

    def test_no_report_when_nothing_was_saved_or_clips_are_appended(self):
        self.assertIsNone(run(FakeStore((None, "duplicate")), 12.0).ui)
        self.assertIsNone(run(FakeStore(({"id": "c", "start": 3.0}, "appended")), -1.0).ui)


if __name__ == "__main__":
    unittest.main()
