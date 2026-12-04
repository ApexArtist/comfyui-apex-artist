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

    def test_green_mode_renders_only_green_clips(self):
        text = board({"id": "a", "track": 1, "start": 0, "duration": 3, "render": False},
                     {"id": "b", "track": 2, "start": 6, "duration": 3, "selected": True},
                     {"id": "c", "track": 1, "start": 3, "duration": 3, "render": True})
        data = sb.storyboard_shots(text, "green")
        self.assertEqual([s["id"] for s in data["shots"]], ["c", "b"])
        self.assertEqual(data["board_shot_count"], 3)
        self.assertEqual([s["board_index"] for s in data["shots"]], [1, 2])
        self.assertEqual(data["end_seconds"], 9.0)
        self.assertEqual(sb.storyboard_shots(text, "all")["shot_count"], 3)
        self.assertNotIn("render", data["shots"][0])
        self.assertNotIn("selected", data["shots"][0])

    def test_marking_and_selecting_do_not_change_the_shot_list(self):
        a = {"id": "a", "track": 1, "start": 0, "duration": 3, "prompt": "x"}
        self.assertEqual(sb.storyboard_shots(board(a), "all"), sb.storyboard_shots(board({**a, "render": False, "selected": True}), "all"))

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
        for kwargs in ({"fps": 0}, {"fps": 24.0}, {"mode": "selected"}):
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

    def test_board_song_sits_on_board_time(self):
        import torch
        spec = sb.board_audio({"file": "song.wav", "start": 1, "duration": 2, "offset": 0.5})
        self.assertEqual(spec, {"file": "song.wav", "start": 1.0, "duration": 2.0, "offset": 0.5})
        self.assertIsNone(sb.board_audio(None))
        for bad in ({"file": ""}, {"file": "a", "start": -1}, "song.wav"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                sb.board_audio(bad)
        wave = torch.arange(10, dtype=torch.float32).reshape(1, 10)
        with mock.patch.object(sb, "input_path", return_value=pathlib.Path(__file__)),                 mock.patch.object(sb, "_decoded_audio", return_value=(wave, 2)):
            audio = sb.load_board_audio(spec)
        self.assertEqual(audio["sample_rate"], 2)
        self.assertEqual(audio["waveform"].tolist(), [[[0, 2, 3, 4, 5]]])


class StoryboardEditorOutputTests(unittest.TestCase):
    def test_editor_outputs_per_shot_lists_for_any_model(self):
        import torch
        audio = {"waveform": torch.ones((1, 2, 1000)), "sample_rate": 100}
        text = json.dumps({"version": 1, "tracks": 3, "audio": {"file": "song.wav"}, "clips": [
            {"id": "b", "track": 2, "start": 2, "duration": 3, "prompt": "wide beach"},
            {"id": "a", "track": 1, "start": 0, "duration": 2, "prompt": "close-up"}]})
        with mock.patch.object(sb, "load_board_audio", return_value=audio):
            out = sb.ApexStoryboardEditor.execute(text, "green", 24)
        shot_list, count, end, images, prompts, clips, starts, lengths, song = out.args
        self.assertIs(song, audio)
        self.assertEqual(out.ui["apex_storyboard_rendering"], ["a", "b"])
        self.assertEqual(sb.ApexStoryboardEditor.execute(board({"id": "a", "duration": 2}), "all", 24).args[8]["waveform"].shape[-1], 88200)
        self.assertEqual(sb.ApexStoryboardEditor.define_schema().inputs.__len__(), 3)
        self.assertEqual([i.id for i in sb.ApexStoryboardShot.define_schema().inputs], ["shot_list", "index"])
        self.assertEqual((count, end), (2, 5.0))
        self.assertEqual(prompts, ["close-up", "wide beach"])
        self.assertEqual([tuple(i.shape) for i in images], [(1, 64, 64, 3)] * 2)
        self.assertEqual([c["waveform"].shape[-1] for c in clips], [200, 300])
        self.assertEqual((starts, lengths), ([0.0, 2.0], [2.0, 3.0]))
        self.assertEqual(json.loads(shot_list)["shot_count"], 2)
        schema = sb.ApexStoryboardEditor.define_schema()
        self.assertEqual([o.is_output_list for o in schema.outputs], [False] * 3 + [True] * 5 + [False])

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
