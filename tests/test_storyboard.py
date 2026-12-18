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
        # The widgets keep their order; the optional images socket comes after them.
        self.assertEqual([i.id for i in sb.ApexStoryboardEditor.define_schema().inputs], ["storyboard", "mode", "fps", "images"])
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


class TemplateSlotTests(unittest.TestCase):
    def test_empty_template_slots_are_not_rendered_until_filled(self):
        data = sb.storyboard_shots(board(
            {"id": "a", "track": 1, "start": 0, "duration": 3, "image": "storyboard/a.png"},
            {"id": "slot", "track": 2, "start": 3, "duration": 3, "auto": True},
            {"id": "typed", "track": 2, "start": 6, "duration": 3, "auto": True, "prompt": "a beach"},
            {"id": "empty", "track": 2, "start": 9, "duration": 3}), "all")
        self.assertEqual([s["id"] for s in data["shots"]], ["a", "typed", "empty"])


class GetImagesTests(unittest.TestCase):
    def test_per_track_image_sockets_grow_from_three_and_are_lazy(self):
        schema = sb.ApexStoryboardEditor.define_schema()
        images = schema.inputs[3]
        self.assertTrue(images.optional)
        self.assertEqual(images.template.min, 3)
        self.assertEqual(images.template.names[:3], ["images_V1", "images_V2", "images_V3"])
        self.assertTrue(images.template.input.lazy)
        self.assertTrue(schema.is_output_node)
        self.assertEqual([sb.socket_track(n) for n in ("images_V1", "images_V12", "images_X", "images_V99")], [1, 12, None, None])

    def test_only_the_get_images_run_asks_for_the_images(self):
        fetch = json.dumps({"version": 1, "clips": [], "fetch": True})
        self.assertTrue(sb.is_fetch(fetch))
        for text in (board(), "", "not json", json.dumps({"fetch": "yes"})):
            self.assertFalse(sb.is_fetch(text))
        sockets = {"images_V1": (None, "images.images_V1"), "images_V3": (None, "images.images_V3")}
        self.assertEqual(sb.ApexStoryboardEditor.check_lazy_status(fetch, "green", 24, sockets),
                         ["images.images_V1", "images.images_V3"])
        self.assertEqual(sb.ApexStoryboardEditor.check_lazy_status(fetch, "green", 24, ({}, "images")), [])
        self.assertEqual(sb.ApexStoryboardEditor.check_lazy_status(board({"id": "a"}), "green", 24, sockets), [])

    def test_get_images_saves_each_picture_once_and_renders_nothing(self):
        import torch
        with tempfile.TemporaryDirectory() as tmp:
            fake = types.SimpleNamespace(get_input_directory=lambda: tmp)
            red, blue = torch.zeros((1, 8, 8, 3)), torch.zeros((1, 8, 8, 3))
            red[..., 0] = 1.0
            blue[..., 2] = 1.0
            batch = torch.cat([red, blue, red])
            text = json.dumps({"version": 1, "clips": [], "fetch": True})
            with mock.patch.dict(sys.modules, {"folder_paths": fake}):
                out = sb.ApexStoryboardEditor.execute(text, "green", 24, images={"images_V2": batch, "images_V1": red, "images_V3": None})
                again = sb.save_incoming_images(red)
            per_track = out.ui["apex_storyboard_images"]
            self.assertEqual([item["track"] for item in per_track], [1, 2])
            self.assertEqual(per_track[0]["names"], again)
            names = per_track[1]["names"]
            self.assertEqual(len(names), 3)
            self.assertEqual(names[0], names[2])
            self.assertNotEqual(names[0], names[1])
            self.assertEqual(again, names[:1])
            self.assertTrue(all(n.startswith("storyboard/sbin-") and n.endswith(".png") for n in names))
            self.assertEqual(sorted(p.name for p in pathlib.Path(tmp, "storyboard").iterdir()),
                             sorted({n.split("/")[1] for n in names}))
            self.assertNotIn("apex_storyboard_rendering", out.ui)  # a Get images run never marks clips rendered
            self.assertEqual(out.args[1], 0)
            self.assertEqual(json.loads(out.args[0])["shots"], [])


class QueuedAloneTests(unittest.TestCase):
    def test_refuses_to_mark_clips_when_nothing_downstream_runs(self):
        text = board({"id": "a", "track": 1, "start": 0, "duration": 2})
        alone = types.SimpleNamespace(unique_id="7", execution_list=types.SimpleNamespace(blocking={"7": {}}))
        fed = types.SimpleNamespace(unique_id="7", execution_list=types.SimpleNamespace(blocking={"7": {"9": {0: True}}}))
        with mock.patch.object(sb.ApexStoryboardEditor, "hidden", alone, create=True), self.assertRaises(ValueError):
            sb.ApexStoryboardEditor.execute(text, "all", 24)
        with mock.patch.object(sb.ApexStoryboardEditor, "hidden", fed, create=True):
            self.assertEqual(sb.ApexStoryboardEditor.execute(text, "all", 24).ui["apex_storyboard_rendering"], ["a"])
        self.assertTrue(sb.feeds_this_queue(None))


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

class StoryboardLimitTests(unittest.TestCase):
    def test_board_clip_limit(self):
        data = {"layout": {"limit": 20}, "clips": [{"duration": 20}]}
        self.assertEqual(sb.storyboard_shots(json.dumps(data))["shots"][0]["frames"], 480)
        for limit in [15, 0, True, "20", float("inf")]:
            data["layout"]["limit"] = limit
            with self.assertRaises(ValueError):
                sb.storyboard_shots(json.dumps(data))
