# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 ApexArtist
"""Which reference tokens a video codec considers redundant.

Independent implementation of the idea in "On-Policy Codec Distillation for Efficient All-in-One Video
Generation" (arXiv:2611.31184): re-encode a reference with x264 and keep only the 32x32 px tokens where the
encoder had to spend motion or residual. No code from the authors' release is used.

PyAV exposes H.264 motion vectors but not the residual, so the residual is rebuilt from the decoded luma:
decoded minus motion-compensated previous frame, or decoded minus an estimated intra prediction. The masks are
therefore close to, not identical to, the ones the CodecOPSD LoRA was trained on.
"""

import math
from fractions import Fraction
from functools import lru_cache

import numpy as np
import torch
import torch.nn.functional as F

TOKEN = 32
MB = 16
CHUNK_FRAMES = 17       # the H3 video VAE encodes 17-frame chunks: one frame, then four groups of four
ENCODE_FPS = 16
INTRA_LAMBDA = 10.0     # rough x264 rate weight at the crf used for pictures

VIDEO = {"preset": "ultrafast", "crf": 33, "gop": 250, "motion": 5.0, "residual": 1.0}
PICTURE = {"preset": "superfast", "crf": 35, "gop": 1, "motion": 4.0, "residual": 1.5}
PICTURE_TEXT_SCALE = 0.25   # the text encoder keeps more of a picture than the video model does


def token_frame_starts(frames):
    """First pixel frame of every H3 latent frame."""
    starts = []
    for chunk in range(0, frames, CHUNK_FRAMES):
        starts.append(chunk)
        starts.extend(range(chunk + 1, min(chunk + CHUNK_FRAMES, frames), 4))
    return starts


def to_uint8(images):
    """IMAGE [T, H, W, C] in 0..1 -> uint8 numpy RGB."""
    return images[..., :3].float().clamp(0, 1).mul(255).round().to(torch.uint8).cpu().contiguous().numpy()


def _codec_round_trip(rgb, cfg):
    """x264 encode + decode. Yields (source luma, decoded luma, motion vector array or None) per frame."""
    import av

    _, height, width, _ = rgb.shape
    enc = av.CodecContext.create("libx264", "w")
    enc.width, enc.height, enc.pix_fmt = width, height, "yuv444p"
    enc.framerate = ENCODE_FPS
    enc.time_base = Fraction(1, ENCODE_FPS)
    gop = cfg["gop"]
    enc.options = {
        "preset": cfg["preset"], "crf": str(cfg["crf"]), "g": str(gop),
        "x264-params": f"keyint={gop}:min-keyint={gop}:scenecut=0:bframes=0:ref=1:aq-mode=0:no-deblock=1",
    }
    # x264's decisions depend on its thread count, so it must not follow the machine's
    enc.thread_count = max(1, (height + MB - 1) // MB // 2)
    dec = av.CodecContext.create("h264", "r")
    dec.options = {"flags2": "+export_mvs"}

    sources, decoded = [], []

    def drain(packets):
        for packet in packets:
            decoded.extend(dec.decode(packet))

    for i, image in enumerate(rgb):
        frame = av.VideoFrame.from_ndarray(image, format="rgb24").reformat(format="yuv444p")
        frame.pts = i
        frame.time_base = enc.time_base
        sources.append(_luma(frame))
        drain(enc.encode(frame))
    drain(enc.encode(None))
    decoded.extend(dec.decode(None))
    if len(decoded) != len(sources):
        raise RuntimeError(f"Apex CodecOPSD: the codec returned {len(decoded)} of {len(sources)} frames")
    for source, frame in zip(sources, decoded):
        side = frame.side_data.get("MOTION_VECTORS")
        yield source, _luma(frame), None if side is None else side.to_ndarray()


def _luma(frame):
    plane = frame.planes[0]
    rows = np.frombuffer(plane, np.uint8).reshape(-1, plane.line_size)
    return rows[:frame.height, :frame.width].astype(np.int16)


@lru_cache
def _directional_modes(n):
    """H.264's directional intra predictions of an n x n block (n = 4 or 8), as weights [6, n * n, 3n + 1] over its
    neighbours: left column bottom to top, corner, then the top row and the row to its right."""
    size, corner = 3 * n + 1, n

    def smooth(center):
        w = torch.zeros(size)
        for offset, share in ((-1, 0.25), (0, 0.5), (1, 0.25)):
            w[min(max(center + offset, 0), size - 1)] += share
        return w

    def between(first):
        w = torch.zeros(size)
        for i in (first, first + 1):
            w[min(max(i, 0), size - 1)] += 0.5
        return w

    modes = []
    for mode in ("down_left", "down_right", "vertical_right", "horizontal_down", "vertical_left", "horizontal_up"):
        for y in range(n):
            for x in range(n):
                if mode == "down_left":
                    w = smooth(corner + x + y + 2)
                elif mode == "down_right":
                    w = smooth(corner + x - y)
                elif mode == "vertical_left":
                    first = corner + 1 + x + y // 2
                    w = smooth(first + 1) if y % 2 else between(first)
                elif mode == "horizontal_up":  # mirrored: walks down the left column and stops at its last pixel
                    z, row = x + 2 * y, y + x // 2
                    at = corner - 1 - row
                    if z > 2 * n - 3:
                        w = torch.zeros(size)
                        w[0] = 1.0
                    else:
                        w = smooth(at - 1) if x % 2 else between(at - 1)
                else:
                    # vertical_right and horizontal_down are mirror images across the diagonal
                    u, v, sign = (x, y, 1) if mode == "vertical_right" else (y, x, -1)
                    z, at = 2 * u - v, corner + sign * (u - v // 2)
                    if z < -1:
                        w = smooth(corner - sign * (v - 2 * u - 1))
                    elif z == -1:
                        w = smooth(corner)
                    elif z % 2:
                        w = smooth(at)
                    else:
                        w = between(at if sign > 0 else at - 1)
                modes.append(w)
    return torch.stack(modes).reshape(6, n * n, size)


def _intra_sad(luma, n):
    """Per macroblock, the summed absolute difference to the best intra prediction of its n x n blocks."""
    y = torch.from_numpy(luma).float()
    h, w = y.shape
    rows, cols = h // n, w // n
    pad = F.pad(F.pad(y[None, None], (0, n, 0, 0), mode="replicate"), (1, 0, 1, 0), value=128.0)[0, 0]
    top = pad[0:h:n].unfold(1, 2 * n + 1, n)[:, :cols]                        # corner, top row, row to its right
    left = pad[1:h + 1, 0:w:n].reshape(rows, n, cols).permute(0, 2, 1)
    edge = torch.cat([left.flip(2), top], 2)                                  # [rows, cols, 3n + 1]
    if n == 8:  # H.264 smooths the neighbours of 8x8 blocks
        wide = F.pad(edge, (1, 1), mode="replicate")
        edge = (wide[..., :-2] + 2 * wide[..., 1:-1] + wide[..., 2:]) / 4
    above, side, corner = edge[..., n + 1:2 * n + 1], edge[..., :n].flip(2), edge[..., n]
    blocks = y.reshape(rows, n, cols, n).permute(0, 2, 1, 3)
    shape = (rows, cols, n, n)
    predictions = [above[:, :, None].expand(shape), side[..., None].expand(shape),
                   ((above.mean(2) + side.mean(2)) / 2)[..., None, None].expand(shape)]
    if n == 16:  # plane prediction
        step = torch.arange(1, 9, dtype=torch.float32)
        ends = torch.cat([corner[..., None], above], 2), torch.cat([corner[..., None], side], 2)
        slope_x, slope_y = (5 * (step * (e[..., 9:17] - e[..., :8].flip(2))).sum(2) / 64 for e in ends)
        line = torch.arange(16, dtype=torch.float32) - 7
        plane = ((above[..., -1] + side[..., -1])[..., None, None]
                 + slope_x[..., None, None] * line + slope_y[..., None, None] * line[:, None])
        predictions.append(plane.clamp(0, 255))
    else:
        predictions.extend((edge @ weights.T).reshape(shape) for weights in _directional_modes(n))
    best = torch.stack([(blocks - p.round()).abs().sum((2, 3)) for p in predictions]).amin(0)
    k = MB // n
    return best.reshape(rows // k, k, cols // k, k).sum((1, 3))


def _intra_residual(source, decoded):
    """Estimated intra residual per macroblock: pick a partition as the encoder would, then measure it."""
    sizes, header_bits = (16, 8, 4), (4, 16, 72)
    cost = torch.stack([_intra_sad(source, n) + INTRA_LAMBDA * bits for n, bits in zip(sizes, header_bits)])
    sad = torch.stack([_intra_sad(decoded, n) for n in sizes])
    return sad.gather(0, cost.argmin(0, keepdim=True))[0].numpy()


def _inter_signals(source, decoded, previous, vectors):
    """(squared motion, absolute residual) per macroblock of a predicted frame."""
    h, w = decoded.shape
    rows, cols = h // MB, w // MB
    dx = np.zeros((rows, cols), np.int32)
    dy = np.zeros((rows, cols), np.int32)
    known = np.zeros((rows, cols), bool)
    if vectors is not None and len(vectors):
        # ultrafast x264 searches whole macroblocks at full pixels: one integer vector per block
        r = np.clip((vectors["dst_y"].astype(np.int32)) // MB, 0, rows - 1)
        c = np.clip((vectors["dst_x"].astype(np.int32)) // MB, 0, cols - 1)
        scale = np.maximum(vectors["motion_scale"].astype(np.int32), 1)
        dx[r, c] = np.rint(vectors["motion_x"] / scale).astype(np.int32)
        dy[r, c] = np.rint(vectors["motion_y"] / scale).astype(np.int32)
        known[r, c] = True
    yy = np.arange(h)[:, None] + dy.repeat(MB, 0).repeat(MB, 1)
    xx = np.arange(w)[None] + dx.repeat(MB, 0).repeat(MB, 1)
    predicted = previous[np.clip(yy, 0, h - 1), np.clip(xx, 0, w - 1)]
    residual = np.abs(decoded - predicted).reshape(rows, MB, cols, MB).sum((1, 3)).astype(np.float32)
    if not known.all():
        intra = _intra_residual(source, decoded)
        residual[~known] = intra[~known]
    return (dx * dx + dy * dy).astype(np.float32), residual


def codec_signals(rgb, cfg):
    """(motion px, mean absolute residual) per token, each [latent frames, H / 32, W / 32]."""
    frames, h, w, _ = rgb.shape
    if h % TOKEN or w % TOKEN:
        raise ValueError(f"Apex CodecOPSD: reference size {w}x{h} is not a multiple of {TOKEN}")
    motion, residual, previous = [], [], None
    for i, (source, decoded, vectors) in enumerate(_codec_round_trip(rgb, cfg)):
        if i % cfg["gop"] == 0:
            res = _intra_residual(source, decoded)
            mov = np.zeros_like(res)
        else:
            mov, res = _inter_signals(source, decoded, previous, vectors)
        previous = decoded
        k = TOKEN // MB
        grid = (h // TOKEN, k, w // TOKEN, k)
        motion.append(mov.reshape(grid).max((1, 3)))
        residual.append(res.reshape(grid).sum((1, 3)))
    starts = token_frame_starts(frames)
    motion = np.maximum.reduceat(np.stack(motion), starts)
    residual = np.maximum.reduceat(np.stack(residual), starts)
    return np.sqrt(motion), residual / (TOKEN * TOKEN)


def _percentile_rank(values):
    """Rank of every value in [0, 1], ties sharing their mean rank."""
    _, inverse, counts = np.unique(values, return_inverse=True, return_counts=True)
    if len(counts) < 2:
        return np.zeros(values.shape, np.float64)
    mean_rank = np.cumsum(counts) - (counts + 1) / 2
    return (mean_rank[inverse] / (values.size - 1)).reshape(values.shape)


def _threshold(motion, residual, cfg, height, width, scale=1.0):
    motion_px = cfg["motion"] * scale * math.sqrt(height * width / (480 * 640))
    limit = cfg["residual"] * scale
    if cfg is PICTURE:  # larger pictures have less detail per token
        limit *= math.sqrt(1024 / max(1024, min(height, width)))
    return (motion >= motion_px) | (residual > limit)


def _at_least_one(keep):
    if not keep.any():
        keep.flat[0] = True
    return keep


def picture_masks(image, strength=1.0):
    """(video-model keep, text-encoder keep) of one picture [1, H, W, C]: bool [1, H / 32, W / 32].

    `strength` scales the trained thresholds: higher drops more."""
    rgb = to_uint8(image[:1])
    h, w = rgb.shape[1:3]
    motion, residual = codec_signals(rgb, PICTURE)
    keep = _at_least_one(_threshold(motion, residual, PICTURE, h, w, strength))
    text = _threshold(motion, residual, PICTURE, h, w, strength * PICTURE_TEXT_SCALE) | keep
    return torch.from_numpy(keep), torch.from_numpy(text)


def video_mask(frames, drop):
    """Keep mask of a reference video: at least `drop` of its tokens go, least informative first."""
    rgb = to_uint8(frames)
    h, w = rgb.shape[1:3]
    motion, residual = codec_signals(rgb, VIDEO)
    keep = _threshold(motion, residual, VIDEO, h, w)
    if drop > 0 and 1.0 - keep.mean() < drop:
        score = _percentile_rank(residual) * (1.0 + _percentile_rank(motion))
        count = max(1, round((1.0 - drop) * score.size))
        keep = np.zeros(score.size, bool)
        keep[np.argsort(-score, axis=None, kind="stable")[:count]] = True
        keep = keep.reshape(score.shape)
    return torch.from_numpy(_at_least_one(keep))


def video_text_masks(keep, frames, fps=24):
    """Text-encoder masks of a reference video: H3 shows it at 2 fps, two sampled frames per vision block."""
    starts = token_frame_starts(frames)
    sampled = list(range(0, frames, fps // 2))
    if len(sampled) % 2:
        sampled.append(sampled[-1])
    index = np.searchsorted(starts, sampled, side="right") - 1
    return [keep[index[i]] | keep[index[i + 1]] for i in range(0, len(index), 2)]
