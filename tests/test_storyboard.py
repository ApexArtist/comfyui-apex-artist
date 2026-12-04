import importlib
import json
import pathlib
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1]))
pkg = types.ModuleType("storyboard_test")
pkg.__path__ = [str(ROOT)]
sys.modules[pkg.__name__] = pkg
sb = importlib.import_module(pkg.__name__ + ".apex_storyboard")


def board(*clips):
    return json.dumps({"version": 1, "tracks": 3, "clips": list(clips)})


class StoryboardShotsTests(unittest.TestCase):
    def test_orders_by_start_then_track_and_frame_aligns(self):
        data = sb.storyboard_shots(board(
            {"id": "b", "track": 2, "start": 3.01, "duration": 3, "image": "storyboard/b.png"},
            {"id": "a", "track": 1, "start": 0, "duration": 3.02, "image": "storyboard/a.png"},
            {"id": "c", "track": 1, "start": 3.01, "duration": 2}))
        self.assertEqual([s["id"] for s in data["shots"]], ["a", "c", "b"])
        self.assertEqual(data["shots"][0]["frames"], 72)
        self.assertEqual(data["shots"][1]["start_frame"], 72)
        self.assertEqual(data["shots"][1]["start_seconds"], 3.0)
        self.assertNotIn("role", data["shots"][0])
        self.assertEqual(data["end_seconds"], 6.0)
        self.assertEqual([s["board_index"] for s in data["shots"]], [0, 1, 2])

    def test_selected_mode_keeps_board_order_and_end(self):
        data = sb.storyboard_shots(board(
            {"id": "a", "track": 1, "start": 0, "duration": 3},
            {"id": "b", "track": 2, "start": 6, "duration": 3, "selected": True}), "selected")
        self.assertEqual(data["shot_count"], 1)
        self.assertEqual(data["board_shot_count"], 2)
        self.assertEqual(data["shots"][0]["board_index"], 1)
        self.assertEqual(data["end_seconds"], 9.0)

    def test_old_role_field_is_ignored_and_empty_board(self):
        data = sb.storyboard_shots(board({"id": "a", "track": 3, "start": 0, "duration": 1, "role": "singing"}))
        self.assertNotIn("role", data["shots"][0])
        self.assertEqual(sb.storyboard_shots("")["shots"], [])

    def test_rejects_bad_data(self):
        bad = [
            "{nope",
            json.dumps({"clips": {}}),
            board({"id": "a", "track": 0, "start": 0, "duration": 1}),
            board({"id": "a", "track": 1, "start": -1, "duration": 1}),
            board({"id": "a", "track": 1, "start": 0, "duration": 16}),
            board({"id": "a", "track": 1, "start": 0, "duration": 0.001}),
            board({"id": "a", "track": 1, "start": 0, "duration": True}),
            board({"id": "a", "track": 1, "start": 0, "duration": 1, "image": 5}),
            board({"id": "a"}, {"id": "a", "start": 4}),
        ]
        for text in bad:
            with self.subTest(text=text), self.assertRaises(ValueError):
                sb.storyboard_shots(text)
        for kwargs in ({"fps": 0}, {"fps": 24.0}, {"mode": "some"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                sb.storyboard_shots(board(), **kwargs)

    def test_shot_lookup(self):
        text = json.dumps(sb.storyboard_shots(board(
            {"id": "a", "track": 1, "start": 0, "duration": 3}, {"id": "b", "track": 2, "start": 3, "duration": 3})))
        self.assertEqual(sb.storyboard_shot(text, 0)[0]["id"], "a")
        self.assertEqual(sb.storyboard_shot(text, 1), (json.loads(text)["shots"][1], True))
        for index in (2, -1):
            with self.assertRaises(ValueError):
                sb.storyboard_shot(text, index)
        with self.assertRaises(ValueError):
            sb.storyboard_shot('{"version": 2, "shots": []}', 0)
        with self.assertRaises(ValueError):
            sb.storyboard_shot(json.dumps(sb.storyboard_shots(board())), 0)


class StoryboardAudioTests(unittest.TestCase):
    def test_window_cuts_and_pads(self):
        import torch
        audio = {"waveform": torch.arange(10, dtype=torch.float32).reshape(1, 1, 10), "sample_rate": 2}
        self.assertEqual(sb.audio_window(audio, 1, 2)["waveform"].tolist(), [[[2, 3, 4, 5]]])
        self.assertEqual(sb.audio_window(audio, 4, 1.5)["waveform"].tolist(), [[[8, 9, 0]]])
        self.assertEqual(sb.audio_window(audio, 1, 2)["sample_rate"], 2)
        silent = sb.audio_window(None, 0, 0.5)
        self.assertEqual(tuple(silent["waveform"].shape), (1, 2, 22050))

    def test_peaks_are_normalised_per_bucket(self):
        import torch
        wave = torch.zeros((1, 2, 400))
        wave[0, 1, 150] = -0.5
        wave[0, 0, 390] = 0.25
        data = sb.audio_peaks({"waveform": wave, "sample_rate": 100}, per_second=1)
        self.assertEqual(data["duration"], 4.0)
        self.assertEqual(data["peaks"], [0.0, 1.0, 0.0, 0.5])


class StoryboardEditorOutputTests(unittest.TestCase):
    def test_editor_outputs_per_shot_lists_for_any_model(self):
        import torch
        audio = {"waveform": torch.ones((1, 2, 1000)), "sample_rate": 100}
        out = sb.ApexStoryboardEditor.execute(board(
            {"id": "b", "track": 2, "start": 2, "duration": 3, "prompt": "wide beach"},
            {"id": "a", "track": 1, "start": 0, "duration": 2, "prompt": "close-up"}), "all", 24, audio)
        shot_list, count, end, images, prompts, clips, starts, lengths = out.args
        self.assertEqual((count, end), (2, 5.0))
        self.assertEqual(prompts, ["close-up", "wide beach"])
        self.assertEqual([tuple(i.shape) for i in images], [(1, 64, 64, 3)] * 2)
        self.assertEqual([c["waveform"].shape[-1] for c in clips], [200, 300])
        self.assertEqual((starts, lengths), ([0.0, 2.0], [2.0, 3.0]))
        self.assertEqual(json.loads(shot_list)["shot_count"], 2)
        schema = sb.ApexStoryboardEditor.define_schema()
        self.assertEqual([o.is_output_list for o in schema.outputs], [False] * 3 + [True] * 5)

    def test_shot_outputs_have_no_model_specific_flag(self):
        names = [o.id for o in sb.ApexStoryboardShot.define_schema().outputs]
        self.assertEqual(names, ["image", "has_image", "start_seconds", "duration_seconds", "frames", "track",
                                 "prompt", "is_last", "audio"])


class StoryboardImageTests(unittest.TestCase):
    def test_image_path_stays_in_input_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp, "input")
            (root / "storyboard").mkdir(parents=True)
            (root / "storyboard" / "a.png").write_bytes(b"x")
            (root / "notes.txt").write_text("x")
            pathlib.Path(tmp, "outside.png").write_bytes(b"x")
            fake = types.SimpleNamespace(
                get_input_directory=lambda: str(root),
                get_annotated_filepath=lambda name: str(root / name),
                filter_files_content_types=lambda files, kinds: [f for f in files if f.endswith(".png")])
            with mock.patch.dict(sys.modules, {"folder_paths": fake}):
                self.assertEqual(sb.image_path("storyboard/a.png"), (root / "storyboard" / "a.png").resolve())
                for name in ("../outside.png", "notes.txt", "storyboard/missing.png"):
                    with self.subTest(name=name), self.assertRaises(ValueError):
                        sb.image_path(name)


if __name__ == "__main__":
    unittest.main()
