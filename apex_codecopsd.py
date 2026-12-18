# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 ApexArtist
"""Apex CodecOPSD: faster MiniMax H3 reference-to-video.

One node around ComfyUI's own MiniMax H3 Reference to Video. It marks the reference tokens a video codec finds
redundant (apex_codecopsd_masks.py) and patches the model to skip them, with the CodecOPSD LoRA applied to the
reference tokens only. Any sampler works after it.

Independent implementation of arXiv:2611.31184; no code from the authors' release is used.
"""

import copy
import logging
import math
import os

import torch
import torch.nn.functional as F

import comfy.ldm.minimax.model as h3
import comfy.model_management
import comfy.model_patcher
import comfy.ops
import comfy.patcher_extension
import comfy.utils
import folder_paths
import node_helpers
import nodes
from comfy_api.latest import io
from comfy_extras.nodes_minimax_h3 import MiniMaxH3ReferenceToVideo

from . import apex_codecopsd_masks as masks

KEY = "apex_codecopsd"
LORA_FILE = "codecopsd_minimax_h3_ref2va.safetensors"
VIDEO_KINDS = ("video", "video_audio")
SIZE_MODES = ["codecopsd", "match", "max"]


# ---------------------------------------------------------------------------------------------------------------
# reference node


def _round32(value):
    return max(32, round(value / 32) * 32)


def _resize(images, width, height):
    if images.shape[1] == height and images.shape[2] == width:
        return images[..., :3]
    samples = images[..., :3].movedim(-1, 1)
    return comfy.utils.common_upscale(samples, width, height, "lanczos", "disabled").movedim(1, -1)


def _picture_at_trained_size(image):
    """Short edge between 1024 and 2048, the range the CodecOPSD LoRA was trained on."""
    h, w = image.shape[1:3]
    short = min(h, w)
    scale = min(max(short, 1024), 2048) / short
    return _resize(image[:1], _round32(w * scale), _round32(h * scale))


def _video_at_output_size(frames, width, height):
    """Down to the output's pixel area, keeping the aspect ratio."""
    h, w = frames.shape[1:3]
    scale = min(1.0, math.sqrt(width * height / (w * h)))
    return _resize(frames, _round32(w * scale), _round32(h * scale))


def _connected(group):
    return {name: value for name, value in (group or {}).items() if value is not None}


def _frames_of(latent_t):
    return sum(h3.FRAME_PER_TOKEN[k % 5] for k in range(latent_t))


def _drop_text(label, keep):
    total, kept = keep.numel(), int(keep.sum())
    return f"{label}: {kept}/{total} tokens kept ({100 * (1 - kept / total):.0f}% dropped)"


class ApexCodecOPSDReference(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        loras = folder_paths.get_filename_list("loras")
        default = next((n for n in loras if os.path.basename(n.replace("\\", "/")) == LORA_FILE), None)
        return io.Schema(
            node_id="ApexCodecOPSDReference",
            display_name="Apex CodecOPSD",
            category="Apex Artist/Video",
            description="Faster MiniMax H3 Reference to Video: drops redundant reference tokens and loads the CodecOPSD "
                        "LoRA. Connect the model and conditioning to any sampler. Use <Picture 1>, <Video 1>, "
                        "<Audio 1> in the prompt.",
            inputs=[
                io.Model.Input("model", tooltip="MiniMax H3 model, after your other LoRAs and Model Sparse Attention."),
                io.Clip.Input("clip"),
                io.Vae.Input("vae", tooltip="MiniMax H3 video VAE."),
                io.Vae.Input("audio_vae", optional=True, tooltip="MiniMax H3 audio VAE, needed for reference audio."),
                io.String.Input("prompt", multiline=True, dynamic_prompts=True),
                io.Int.Input("width", default=1344, min=32, max=nodes.MAX_RESOLUTION, step=32),
                io.Int.Input("height", default=768, min=32, max=nodes.MAX_RESOLUTION, step=32),
                io.Int.Input("length", default=124, min=5, max=3600, step=17, tooltip="Frames at 24 fps (124 = ~5 s)."),
                io.Combo.Input("ref_size", options=SIZE_MODES, default="codecopsd",
                               tooltip="codecopsd: as the LoRA was trained (pictures at a 1024-2048 short edge, videos at "
                                       "the output size). match / max: ComfyUI's own sizing."),
                io.Boolean.Input("codec_pruning", default=True,
                                 tooltip="Off keeps every reference token and skips the LoRA: use it to compare."),
                io.Float.Input("video_drop", default=0.7, min=0.0, max=0.95, step=0.01,
                               tooltip="Minimum fraction of video reference tokens to drop. 0.70 keeps up to 30%. "
                                       "Try 0.35 for fast action to keep up to 65% at higher cost. FPS stays the same."),
                io.Float.Input("picture_pruning", default=1.0, min=0.1, max=4.0, step=0.05,
                               tooltip="How hard to prune pictures. 1.0 as the LoRA was trained: plain areas go, detail stays. "
                                       "Higher is faster and drops more detail."),
                io.Combo.Input("lora_name", options=loras, default=default, tooltip="The CodecOPSD LoRA: " + LORA_FILE),
                io.Float.Input("lora_strength", default=1.0, min=-2.0, max=2.0, step=0.05,
                               tooltip="1.0 as trained. 0 drops the tokens without the LoRA."),
                io.Autogrow.Input("ref_images", optional=True, template=io.Autogrow.TemplatePrefix(
                    input=io.Image.Input("ref_image"), prefix="ref_image_", min=0, max=9)),
                io.Autogrow.Input("ref_videos", optional=True, template=io.Autogrow.TemplatePrefix(
                    input=io.Image.Input("ref_video", tooltip="Reference video frames at 24 fps (2-15 s)"),
                    prefix="ref_video_", min=0, max=3)),
                io.Autogrow.Input("ref_video_audios", optional=True, template=io.Autogrow.TemplatePrefix(
                    input=io.Audio.Input("ref_video_audio", tooltip="Soundtrack of the same-numbered reference video"),
                    prefix="ref_video_audio_", min=0, max=3)),
                io.Autogrow.Input("ref_audios", optional=True, template=io.Autogrow.TemplatePrefix(
                    input=io.Audio.Input("ref_audio", tooltip="Standalone reference audio"),
                    prefix="ref_audio_", min=0, max=3)),
            ],
            outputs=[
                io.Model.Output(display_name="model"),
                io.Conditioning.Output(display_name="positive"),
                io.Latent.Output(display_name="latent"),
                io.String.Output(display_name="report", tooltip="How many tokens each reference kept."),
            ],
        )

    @classmethod
    def execute(cls, model, clip, vae, prompt, width, height, length, ref_size="codecopsd", codec_pruning=True,
                video_drop=0.7, picture_pruning=1.0, lora_name=None, lora_strength=1.0, audio_vae=None, ref_images=None, ref_videos=None, ref_video_audios=None,
                ref_audios=None) -> io.NodeOutput:
        pictures, videos = _connected(ref_images), _connected(ref_videos)
        native_size = ref_size
        if ref_size == "codecopsd":
            native_size = "max"  # the pictures below already fit, so ComfyUI keeps their size
            pictures = {k: _picture_at_trained_size(v) for k, v in pictures.items()}
            videos = {k: _video_at_output_size(v, width, height) for k, v in videos.items()}

        positive, latent = MiniMaxH3ReferenceToVideo.execute(
            clip=clip, prompt=prompt, width=width, height=height, length=length, ref_image_size=native_size, vae=vae,
            audio_vae=audio_vae, ref_images=pictures, ref_videos=videos,
            ref_video_audios=_connected(ref_video_audios), ref_audios=_connected(ref_audios)).result

        refs = positive[0][1].get("minimax_refs") or []
        if not codec_pruning:
            return io.NodeOutput(model, positive, latent, "Codec pruning is off: every reference token is kept.")
        marked, report = cls._mark(refs, list(pictures.values()), list(videos.values()), video_drop, picture_pruning)
        if report:
            model = patch_model(model, lora_name, lora_strength)
            positive = node_helpers.conditioning_set_values(positive, {"minimax_refs": marked})
        text = "\n".join(report) or "No picture or video references to prune."
        logging.info("[Apex CodecOPSD] " + text.replace("\n", "; "))
        return io.NodeOutput(model, positive, latent, text)

    @staticmethod
    def _mark(refs, pictures, videos, video_drop, picture_pruning=1.0):
        marked, report = [], []
        pictures, videos = iter(pictures), iter(videos)
        counts = {"Picture": 0, "Video": 0}
        for block in refs:
            kind = block["kind"]
            width, height = block.get("latent_w", 0) * 16, block.get("latent_h", 0) * 16
            if kind == "image":
                keep, text = masks.picture_masks(_resize(next(pictures)[:1], width, height), picture_pruning)
                name, text = "Picture", [text[0]]
            elif kind in VIDEO_KINDS:
                count = _frames_of(block["latent_t"])
                keep = masks.video_mask(_resize(next(videos)[:count], width, height), video_drop)
                name, text = "Video", masks.video_text_masks(keep, count)
            else:
                marked.append(block)
                continue
            comfy.model_management.throw_exception_if_processing_interrupted()
            counts[name] += 1
            report.append(_drop_text(f"{name} {counts[name]}", keep))
            marked.append({**block, KEY: {"keep": keep.reshape(-1), "text": [t.reshape(-1) for t in text]}})
        return marked, report


# ---------------------------------------------------------------------------------------------------------------
# token drop


def text_rows_to_keep(tags, vision_masks):
    """Keep mask over the text rows, or None when the vision blocks do not line up with the masks.

    H3 tags a whole vision block 0 (its start and end tokens included) and plain text 1."""
    tags = tags.reshape(-1).cpu()
    edges = torch.diff((tags == 0).to(torch.int8), prepend=torch.zeros(1, dtype=torch.int8),
                       append=torch.zeros(1, dtype=torch.int8))
    starts = (edges == 1).nonzero().flatten().tolist()
    stops = (edges == -1).nonzero().flatten().tolist()
    if len(starts) != len(vision_masks):
        return None
    keep = torch.ones(tags.numel(), dtype=torch.bool)
    for start, stop, mask in zip(starts, stops, vision_masks):
        if stop - start - 2 != mask.numel():
            return None
        keep[start + 1:stop - 1] = mask
    return keep


def pack_rows(latent, keep):
    """The kept 2x2-patch rows of a condition latent, as a one-patch-high latent that patchifies to just those."""
    rows = h3.patchify_video(latent.to(torch.float32))[keep.to(latent.device)]
    channels = latent.shape[1]
    return rows.view(-1, channels, 2, 2).permute(1, 2, 0, 3).reshape(1, channels, 1, 2, -1)


def prune_layout(full, text_keep, ref_keeps):
    """The packed layout without the dropped rows; kept rows stay at their original rotary positions."""
    keep = torch.ones(full.seq_len, dtype=torch.bool)
    refs = iter(ref_keeps)
    for start, stop, kind in full.segments:
        mask = None
        if kind == "text":
            mask = text_keep
        elif kind == "ref_img":
            mask = next(refs)
        if mask is not None:
            keep[start:stop] = mask
    new_row = keep.cumsum(0) - 1
    layout = copy.copy(full)
    layout.seq_len = int(keep.sum())
    layout.position_ids = full.position_ids[keep]
    video, audio = keep[full.img_pos], keep[full.audio_pos]
    layout.img_pos, layout.img_update = new_row[full.img_pos[video]], full.img_update[video]
    layout.audio_pos, layout.audio_update = new_row[full.audio_pos[audio]], full.audio_update[audio]
    segments, row = [], 0
    for start, stop, kind in full.segments:
        count = int(keep[start:stop].sum())
        segments.append((row, row + count, kind))
        row += count
    layout.segments = segments
    if text_keep is not None:
        layout.signature = (int(text_keep.sum()),) + tuple(full.signature[1:])
    return layout


class TokenDrop:
    """DIFFUSION_MODEL wrapper: runs the H3 model without the reference tokens the codec masks drop."""

    def __init__(self):
        self.source = self.signature = self.plan = None

    def __call__(self, executor, x, timestep, context, transformer_options, minimax_payload=None, **kwargs):
        # the block patch reads block weights itself, which must not race ComfyUI's async weight prefetch
        transformer_options["prefetch_dynamic_vbars"] = False
        payload = minimax_payload or {}
        if any(KEY in block for block in payload.get("refs") or ()):
            payload, text_keep = self._plan(payload, x, context)
            if text_keep is not None:
                context = context[:, text_keep.to(context.device)]
            minimax_payload = payload
        return executor(x, timestep, context, transformer_options, minimax_payload=minimax_payload, **kwargs)

    def _plan(self, payload, x, context):
        video, audio = x[0], x[1]
        signature = (context.shape[1], video.shape[2], (video.shape[3] + 1) // 2 * 2,
                     (video.shape[4] + 1) // 2 * 2, audio.shape[-1])
        if self.source is payload and self.signature == signature:
            return self.plan
        full = payload.get("layout")
        if full is None or tuple(full.signature) != signature:
            full = h3.PackedLayout(*signature, keyframes=payload.get("keyframes"), refs=payload.get("refs"))

        ref_rows = [stop - start for start, stop, kind in full.segments if kind == "ref_img"]
        visual = [b for b in payload["refs"] if b["kind"] == "image" or b["kind"] in VIDEO_KINDS]
        ref_keeps = []
        for block, rows in zip(visual, ref_rows):
            keep = block.get(KEY, {}).get("keep")
            # a context window crops long references: keep those whole
            ref_keeps.append(keep if keep is not None and keep.numel() == rows else None)

        new = dict(payload)
        latents = list(payload["cond_video_latents"])
        first_ref = len(latents) - len(visual)
        for i, keep in enumerate(ref_keeps):
            if keep is not None:
                latents[first_ref + i] = pack_rows(latents[first_ref + i], keep)
        new["cond_video_latents"] = latents

        text_keep, tags = None, payload.get("text_token_tags")
        if tags is not None and tags.numel() == signature[0] and all(KEY in b for b in visual):
            text_keep = text_rows_to_keep(tags, [m for b in visual for m in b[KEY]["text"]])
        if text_keep is not None:
            new["text_token_tags"] = tags.reshape(-1)[text_keep.to(tags.device)]
        new["layout"] = prune_layout(full, text_keep, ref_keeps)
        logging.info(f"[Apex CodecOPSD] model tokens: {full.seq_len} -> {new['layout'].seq_len}"
                     + ("" if text_keep is not None else " (prompt vision tokens kept)"))
        self.source, self.signature, self.plan = payload, signature, (new, text_keep)
        return self.plan


# ---------------------------------------------------------------------------------------------------------------
# LoRA on the reference rows


LAYERS = {  # LoRA file name -> ours
    "attn.to_q": "q", "attn.to_k": "k", "attn.to_v": "v", "attn.to_out.0": "out", "ff.net.0.proj": "fc1", "ff.net.2": "fc2",
}


class ReferenceLoRA(torch.nn.Module):
    """CodecOPSD LoRA weights, a model of their own so ComfyUI can load and offload them with H3."""

    def __init__(self, shapes, scales, offload_device):
        super().__init__()
        self.scales = scales
        self.blocks = torch.nn.ModuleList()
        for layers in shapes:
            block = torch.nn.ModuleDict()
            for name, (inputs, rank, outputs) in layers.items():
                args = dict(bias=False, device=offload_device, dtype=torch.bfloat16)
                block[name + "_down"] = comfy.ops.manual_cast.Linear(inputs, rank, **args)
                block[name + "_up"] = comfy.ops.manual_cast.Linear(rank, outputs, **args)
            self.blocks.append(block)

    def delta(self, index, name, x):
        block = self.blocks[index]
        return block[name + "_up"](block[name + "_down"](x)).mul_(self.scales[index][name])


def read_lora(state, metadata, blocks):
    """LoRA file -> (layer shapes per block, scale per layer, weights under ReferenceLoRA's names)."""
    prefix = "transformer_blocks."
    if not any(k.startswith(prefix) and k.endswith(".lora_A.weight") for k in state):
        raise ValueError("Apex CodecOPSD: this is not a CodecOPSD LoRA. Choose " + LORA_FILE)
    shapes, scales = [{} for _ in range(blocks)], [{} for _ in range(blocks)]
    weights = {}
    for key, down in state.items():
        if not key.endswith(".lora_A.weight"):
            continue
        number, _, layer = key[len(prefix):-len(".lora_A.weight")].partition(".")
        up = state.get(key.replace(".lora_A.", ".lora_B."))
        if layer not in LAYERS or up is None or not number.isdigit() or int(number) >= blocks:
            raise ValueError(f"Apex CodecOPSD: unexpected LoRA weight {key}")
        i, name, rank = int(number), LAYERS[layer], down.shape[0]
        if name == "fc1":  # the file stores [value, gate]; ComfyUI's H3 stores [gate, value]
            value, gate = up.chunk(2, 0)
            up = torch.cat([gate, value], 0)
        shapes[i][name] = (down.shape[1], rank, up.shape[0])
        scales[i][name] = float(metadata.get("lora_alpha", rank)) / rank
        weights[f"blocks.{i}.{name}_down.weight"] = down.to(torch.bfloat16).contiguous()
        weights[f"blocks.{i}.{name}_up.weight"] = up.to(torch.bfloat16).contiguous()
    return shapes, scales, weights


_LOADED = {}  # the last LoRA: the file takes a while to read and the sampler re-runs on every seed


def load_lora(name, blocks):
    path = folder_paths.get_full_path_or_raise("loras", name)
    key = (path, os.path.getmtime(path), len(blocks))
    if key not in _LOADED:
        state, metadata = comfy.utils.load_torch_file(path, safe_load=True, return_metadata=True)
        shapes, scales, weights = read_lora(state, metadata or {}, len(blocks))
        attn, mlp = blocks[0].attn, blocks[0].mlp
        expected = {"q": attn.heads * attn.head_dim, "out": attn.out_proj.weight.shape[0], "fc1": mlp.fc1.weight.shape[0]}
        for layer, size in expected.items():
            if layer in shapes[0] and shapes[0][layer][2] != size:
                raise ValueError(f"Apex CodecOPSD: {name} does not fit this model (is it a MiniMax H3 model?)")
        offload = comfy.model_management.unet_offload_device()
        module = ReferenceLoRA(shapes, scales, offload)
        patcher = comfy.model_patcher.CoreModelPatcher(
            module, load_device=comfy.model_management.get_torch_device(), offload_device=offload)
        module.load_state_dict(weights, assign=patcher.is_dynamic())
        _LOADED.clear()
        _LOADED[key] = patcher
    return _LOADED[key]


def reference_spans(layout):
    """Row ranges of the reference pictures and videos, neighbours joined."""
    spans = []
    for start, stop, kind in layout.segments:
        if kind != "ref_img" or start == stop:
            continue
        if spans and spans[-1][1] == start:
            spans[-1] = (spans[-1][0], stop)
        else:
            spans.append((start, stop))
    return spans


class _AttentionView:
    """A block's attention with the LoRA around its projections, run by ComfyUI's own Attention.forward."""

    def __init__(self, attn, add, names, spans):
        self.heads, self.head_dim = attn.heads, attn.head_dim
        self.q_norm, self.k_norm = attn.q_norm, attn.k_norm
        self.comfy_attention = getattr(attn, "comfy_attention", None)
        self._attn, self._add, self._names, self._spans = attn, add, names, spans

    def qkv_proj(self, x):
        out = self._attn.qkv_proj(x)
        inner = self.heads * self.head_dim
        for slot, name in enumerate("qkv"):
            if name in self._names:
                self._add(name, x, out[:, slot * inner:(slot + 1) * inner], self._spans)
        return out

    def out_proj(self, x):
        out = self._attn.out_proj(x)
        if "out" in self._names:
            self._add("out", x, out, self._spans)
        return out


class LoRABlock:
    """Replaces one H3 block: the same block, with the LoRA on the reference rows only."""

    def __init__(self, block, lora, index, strength):
        self.block, self.lora, self.index, self.strength = block, lora, index, strength

    def _add(self, name, x, out, spans):
        for start, stop in spans:
            out[start:stop] += self.lora.delta(self.index, name, x[start:stop]).mul_(self.strength)

    def _mlp(self, x, spans):
        mlp, names = self.block.mlp, self.lora.scales[self.index]
        hidden = mlp.fc1(x)
        if "fc1" in names:
            self._add("fc1", x, hidden, spans)
        activated = []
        if "fc2" in names:  # fc2 runs fused with its activation, so rebuild its input for the reference rows
            for start, stop in spans:
                gate, value = hidden[start:stop].chunk(2, dim=-1)
                activated.append(F.silu(gate) * value)
        out = comfy.ops.linear_input_act(mlp.fc2, hidden, "swiglu")
        for (start, stop), act in zip(spans, activated):
            out[start:stop] += self.lora.delta(self.index, "fc2", act).mul_(self.strength)
        return out

    def __call__(self, args, extra):
        spans = reference_spans(args["layout"])
        names = self.lora.scales[self.index]
        if not spans or not names:
            return extra["original_block"](args)
        block, x, segments = self.block, args["img"], args["mod_segments"]
        shift_a, scale_a, gate_a, shift_m, scale_m, gate_m = block.adaln_proj(args["t_emb"])
        h = h3._mod_scale_shift(block.norm1(x), shift_a, scale_a, segments)
        view = _AttentionView(block.attn, self._add, names, spans)
        h = h3.Attention.forward(view, h, rope_freqs=args["rope_freqs"], transformer_options=args["transformer_options"])
        x = h3._mod_gate(x, gate_a, h, segments)
        h = h3._mod_scale_shift(block.norm2(x), shift_m, scale_m, segments)
        if h.shape[0] <= h3.MLP_CHUNK_TOKENS:
            h = self._mlp(h, spans)
        else:  # in halves, as ComfyUI does, to save memory
            row = 0
            for part in h.tensor_split(2):
                end = row + part.shape[0]
                local = [(max(a, row) - row, min(b, end) - row) for a, b in spans if a < end and b > row]
                part.copy_(self._mlp(part, local))
                row = end
        return {"img": h3._mod_gate(x, gate_m, h, segments)}


def patch_model(model, lora_name, strength):
    diffusion_model = model.get_model_object("diffusion_model")
    if not isinstance(diffusion_model, h3.MiniMaxH3Model) or isinstance(diffusion_model, h3.MiniMaxH3ImageModel):
        raise ValueError("Apex CodecOPSD: connect a MiniMax H3 reference-to-video model")
    model = model.clone()
    model.add_wrapper_with_key(comfy.patcher_extension.WrappersMP.DIFFUSION_MODEL, KEY, TokenDrop())
    if strength != 0:
        patcher = load_lora(lora_name, diffusion_model.blocks)
        model.set_additional_models(KEY, [patcher])
        for i, block in enumerate(diffusion_model.blocks):
            # replaces Model Sparse Attention's block patch; its attention override still runs inside
            model.set_model_patch_replace(LoRABlock(block, patcher.model, i, strength), "dit", "double_block", i)
    return model
