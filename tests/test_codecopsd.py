import importlib.util
import pathlib
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

import numpy as np
import torch

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load_file(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


masks = load_file("codecopsd_masks_test", ROOT / "apex_codecopsd_masks.py")


def patchify(latent):
    b, c, t, h, w = latent.shape
    x = latent.reshape(b, c, t, 1, h // 2, 2, w // 2, 2)
    return torch.einsum("nctrhpwq->nthwcrpq", x).reshape(b * t * (h // 2) * (w // 2), c * 4)


def load_nodes():
    package = types.ModuleType("apex_codecopsd_pkg")
    package.__path__ = [str(ROOT)]
    latest = MagicMock()
    latest.io.ComfyNode = object
    h3 = MagicMock()
    h3.patchify_video = patchify
    minimax = MagicMock(model=h3)
    comfy = MagicMock()
    comfy.ldm.minimax = minimax
    comfy.ldm.minimax.model = h3
    stubs = {"apex_codecopsd_pkg": package, "apex_codecopsd_pkg.apex_codecopsd_masks": masks, "comfy": comfy,
             "comfy_api": MagicMock(), "comfy_api.latest": latest, "comfy_extras": MagicMock(), "folder_paths": MagicMock(),
             "comfy_extras.nodes_custom_sampler": MagicMock(), "comfy_extras.nodes_minimax_h3": MagicMock(),
             "node_helpers": MagicMock(), "nodes": MagicMock(), "comfy.ldm": comfy.ldm,
             "comfy.ldm.minimax": minimax, "comfy.ldm.minimax.model": h3}
    for name in ("model_management", "model_patcher", "ops", "patcher_extension", "utils"):
        stubs["comfy." + name] = getattr(comfy, name)
    with patch.dict(sys.modules, stubs):
        return load_file("apex_codecopsd_pkg.apex_codecopsd", ROOT / "apex_codecopsd.py")


nodes = load_nodes()


class MaskTests(unittest.TestCase):
    def test_token_frames_follow_the_h3_grid(self):
        self.assertEqual(len(masks.token_frame_starts(124)), 37)
        self.assertEqual(masks.token_frame_starts(22), [0, 1, 5, 9, 13, 17, 18])

    def test_flat_picture_drops_and_detail_stays(self):
        image = torch.full((1, 256, 256, 3), 0.5)
        image[:, :, 128:] = torch.from_numpy(np.random.default_rng(0).random((1, 256, 128, 3), np.float32))
        keep, text = masks.picture_masks(image)
        self.assertEqual(tuple(keep.shape), (1, 8, 8))
        self.assertFalse(keep[0, :, :3].any())
        self.assertTrue(keep[0, :, 5:].all())
        self.assertTrue((text | ~keep).all(), "the text encoder must read every token the model gets")

    def test_at_least_one_token_is_kept(self):
        keep, _ = masks.picture_masks(torch.full((1, 64, 64, 3), 0.5))
        self.assertEqual(int(keep.sum()), 1)

    def test_video_keeps_the_moving_part_and_drops_the_share(self):
        rng = np.random.default_rng(0)
        back = np.repeat(np.repeat(rng.integers(60, 190, (16, 16, 3)), 16, 0), 16, 1).astype(np.float32) / 255
        square = rng.random((64, 64, 3)).astype(np.float32)
        video = np.stack([back] * 22)
        for i in range(22):
            video[i, 96:160, 5 * i:5 * i + 64] = square
        keep = masks.video_mask(torch.from_numpy(video), 0.7)
        self.assertEqual(tuple(keep.shape), (7, 8, 8))
        self.assertLessEqual(float(keep.float().mean()), 0.31)
        self.assertTrue(keep[3:, 3:5].any())
        self.assertFalse(keep[3:, 6:].any())

    def test_video_drop_limits_tokens_without_changing_temporal_grid(self):
        video = torch.from_numpy(np.random.default_rng(12).random((22, 128, 128, 3), dtype=np.float32))
        for drop in (0.35, 0.70):
            keep = masks.video_mask(video, drop)
            self.assertEqual(tuple(keep.shape), (7, 4, 4))
            self.assertLessEqual(int(keep.sum()), round((1 - drop) * keep.numel()))
            self.assertGreater(int(keep.sum()), 0)

    def test_text_masks_pair_the_2fps_frames(self):
        keep = torch.zeros(37, 2, 2, dtype=torch.bool)
        keep[0, 0, 0] = True
        blocks = masks.video_text_masks(keep, 124)
        self.assertEqual(len(blocks), 6)
        self.assertEqual([int(b.sum()) for b in blocks], [1, 0, 0, 0, 0, 0])


class NodeTests(unittest.TestCase):
    def test_text_rows(self):
        tags = torch.tensor([1, 0, 0, 0, 0, 1, 0, 0, 0, 1])
        keep = nodes.text_rows_to_keep(tags, [torch.tensor([True, False]), torch.tensor([False])])
        self.assertEqual(keep.int().tolist(), [1, 1, 1, 0, 1, 1, 1, 0, 1, 1])
        self.assertIsNone(nodes.text_rows_to_keep(tags, [torch.tensor([True, False])]))
        self.assertIsNone(nodes.text_rows_to_keep(tags, [torch.tensor([True]), torch.tensor([True])]))

    def test_packed_rows_patchify_back(self):
        latent = torch.randn(1, 24, 2, 8, 6)
        keep = torch.rand(24) > 0.5
        keep[0] = True
        self.assertTrue(torch.equal(patchify(nodes.pack_rows(latent, keep)), patchify(latent)[keep]))

    def test_lora_gate_and_value_are_swapped(self):
        name = "transformer_blocks.0.ff.net.0.proj.lora_%s.weight"
        up = torch.arange(8.0).reshape(4, 2)
        state = {name % "A": torch.ones(2, 3), name % "B": up}
        shapes, scales, weights = nodes.read_lora(state, {"lora_alpha": "4"}, 1)
        self.assertEqual(shapes[0]["fc1"], (3, 2, 4))
        self.assertEqual(scales[0]["fc1"], 2.0)
        self.assertEqual(weights["blocks.0.fc1_up.weight"].float().tolist(), torch.cat([up[2:], up[:2]]).tolist())

    def test_other_loras_are_refused(self):
        with self.assertRaisesRegex(ValueError, "not a CodecOPSD LoRA"):
            nodes.read_lora({"blocks.0.attn.lora_down.weight": torch.ones(1, 1)}, {}, 1)

    def test_neighbouring_spans_join(self):
        layout = types.SimpleNamespace(segments=[(0, 4, "text"), (4, 6, "ref_img"), (6, 9, "ref_img"), (9, 12, "ref_audio"),
                                                 (12, 13, "ref_img"), (13, 20, "video")])
        self.assertEqual(nodes.reference_spans(layout), [(4, 9), (12, 13)])


if __name__ == "__main__":
    unittest.main()
