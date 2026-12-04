"""Apex Storyboard Editor: a multitrack image storyboard whose clips are the shots to generate.

Each clip holds one image (or none), a prompt, a track, a start and a length in seconds. The editor stores the
board as JSON in its own widget, so it travels with the workflow. Nothing in it is tied to one video model: the
editor outputs every shot's image, prompt and audio as lists (downstream nodes run once per shot), plus a shot
list that Apex Storyboard Shot reads one shot at a time inside a loop.
"""
import json
import math
from functools import lru_cache
from pathlib import Path

from comfy_api.latest import io

MAX_SHOT_SECONDS = 15.0
MAX_TRACKS = 16


def _number(value, name, minimum=0.0, maximum=86400.0):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"Apex Storyboard: {name} must be a number.")
    if not minimum <= value <= maximum:
        raise ValueError(f"Apex Storyboard: {name} must be between {minimum:g} and {maximum:g}.")
    return float(value)


def storyboard_shots(text, mode="all", fps=24):
    """Validate the editor JSON and return the frame-aligned shots to generate, in timeline order."""
    if type(fps) is not int or not 1 <= fps <= 120:
        raise ValueError("Apex Storyboard: fps must be a whole number from 1 to 120.")
    if mode not in ("all", "selected"):
        raise ValueError("Apex Storyboard: mode must be 'all' or 'selected'.")
    try:
        board = json.loads(text) if str(text or "").strip() else {"clips": []}
    except (TypeError, ValueError) as exc:
        raise ValueError("Apex Storyboard: the storyboard data is not valid JSON. Undo the last edit or clear the board.") from exc
    clips = board.get("clips") if isinstance(board, dict) else None
    if not isinstance(clips, list):
        raise ValueError("Apex Storyboard: the storyboard data has no clip list.")
    max_frames = round(MAX_SHOT_SECONDS * fps)
    shots, seen = [], set()
    for number, clip in enumerate(clips, 1):
        if not isinstance(clip, dict):
            raise ValueError(f"Apex Storyboard: clip {number} is malformed.")
        clip_id = str(clip.get("id") or f"clip{number}")
        if clip_id in seen:
            raise ValueError(f"Apex Storyboard: two clips share the id {clip_id!r}.")
        seen.add(clip_id)
        track = clip.get("track", 1)
        if type(track) is not int or not 1 <= track <= MAX_TRACKS:
            raise ValueError(f"Apex Storyboard: clip {number} has track {track!r}; tracks are 1 to {MAX_TRACKS}.")
        start = _number(clip.get("start", 0), f"clip {number} start")
        duration = _number(clip.get("duration", 3), f"clip {number} length", 0.0, MAX_SHOT_SECONDS)
        start_frame, frames = round(start * fps), round(duration * fps)
        if frames < 1:
            raise ValueError(f"Apex Storyboard: clip {number} is shorter than one frame.")
        frames = min(frames, max_frames)
        image = clip.get("image") or ""
        if not isinstance(image, str):
            raise ValueError(f"Apex Storyboard: clip {number} image must be a file name.")
        prompt = clip.get("prompt") or ""
        if not isinstance(prompt, str):
            raise ValueError(f"Apex Storyboard: clip {number} prompt must be text.")
        shots.append({"id": clip_id, "track": track, "start_frame": start_frame, "frames": frames,
                      "start_seconds": start_frame / fps, "duration_seconds": frames / fps, "image": image,
                      "prompt": prompt, "selected": bool(clip.get("selected"))})
    shots.sort(key=lambda s: (s["start_frame"], s["track"], s["id"]))
    for position, shot in enumerate(shots):
        shot["board_index"] = position
    chosen = [s for s in shots if mode == "all" or s["selected"]]
    end_frame = max((s["start_frame"] + s["frames"] for s in shots), default=0)
    return {"version": 1, "fps": fps, "mode": mode, "shot_count": len(chosen), "board_shot_count": len(shots),
            "end_seconds": end_frame / fps, "shots": chosen}


@lru_cache(maxsize=8)
def _parsed(shot_list):
    try:
        data = json.loads(shot_list)
    except (TypeError, ValueError) as exc:
        raise ValueError("Apex Storyboard Shot: shot_list is not an Apex Storyboard Editor output.") from exc
    shots = data.get("shots") if isinstance(data, dict) else None
    if not isinstance(shots, list) or data.get("version") != 1:
        raise ValueError("Apex Storyboard Shot: shot_list is not an Apex Storyboard Editor output.")
    return data


def storyboard_shot(shot_list, index):
    data = _parsed(shot_list)
    shots = data["shots"]
    if not shots:
        raise ValueError("Apex Storyboard Shot: there are no shots to generate. Add clips, or select some when mode is 'selected'.")
    if type(index) is not int or not 0 <= index < len(shots):
        raise ValueError(f"Apex Storyboard Shot: index {index} is outside the {len(shots)} shots.")
    return shots[index], index == len(shots) - 1


def image_path(name):
    """Resolve a storyboard image inside ComfyUI's input folder, rejecting anything outside it."""
    import folder_paths
    root = Path(folder_paths.get_input_directory()).resolve()
    path = Path(folder_paths.get_annotated_filepath(name)).resolve()
    if root not in path.parents or not path.is_file():
        raise ValueError(f"Apex Storyboard Shot: image {name!r} is not in the ComfyUI input folder.")
    if not folder_paths.filter_files_content_types([path.name], ["image"]):
        raise ValueError(f"Apex Storyboard Shot: {name!r} is not an image file.")
    return path


def load_image(name):
    import numpy as np
    import torch
    from PIL import Image, ImageOps
    with Image.open(image_path(name)) as raw:
        picture = ImageOps.exif_transpose(raw).convert("RGB")
        array = np.asarray(picture, dtype=np.float32) / 255.0
    return torch.from_numpy(array)[None, ...]


def audio_window(audio, start_seconds, duration_seconds):
    """Cut the clip's stretch of audio; pad with silence past the end so it always matches the clip length."""
    import torch
    if audio is None:
        rate = 44100
        return {"waveform": torch.zeros((1, 2, max(1, round(duration_seconds * rate)))), "sample_rate": rate}
    waveform, rate = audio["waveform"], int(audio["sample_rate"])
    start, length = max(0, round(start_seconds * rate)), max(1, round(duration_seconds * rate))
    piece = waveform[..., start:start + length]
    if piece.shape[-1] < length:
        pad = torch.zeros((*waveform.shape[:-1], length - piece.shape[-1]), dtype=waveform.dtype, device=waveform.device)
        piece = torch.cat([piece, pad], dim=-1)
    return {**audio, "waveform": piece.clone()}


def audio_peaks(audio, per_second=40, max_points=20000):
    """Peak level per time bucket (0-1) for the editor's sound lane."""
    waveform, rate = audio["waveform"], int(audio["sample_rate"])
    mono = waveform.detach().float().abs().reshape(-1, waveform.shape[-1]).amax(dim=0)
    total = mono.shape[-1]
    if total == 0:
        return {"duration": 0.0, "per_second": per_second, "peaks": []}
    points = max(1, min(max_points, round(total / rate * per_second)))
    size = -(-total // points)
    padded = mono.new_zeros(points * size)
    padded[:total] = mono
    peaks = padded.reshape(points, size).amax(dim=1)
    top = float(peaks.max()) or 1.0
    return {"duration": total / rate, "per_second": points / (total / rate),
            "peaks": [round(float(v) / top, 3) for v in peaks]}


def blank_image():
    import torch
    return torch.zeros((1, 64, 64, 3), dtype=torch.float32)


class ApexStoryboardEditor(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="ApexStoryboardEditor", display_name="Apex Storyboard Editor", category="Apex Artist/Video",
            description="Arrange image clips with prompts on tracks over the audio; each clip becomes one shot. "
                        "Works with any model: images, prompts and audio_clips are per-shot lists (the next node runs "
                        "once per shot), or connect shot_list to Apex Storyboard Shot inside a loop.",
            inputs=[io.String.Input("storyboard", multiline=True, default='{"version": 1, "clips": []}',
                                    tooltip="Managed by the editor. Holds tracks, clips, images and selection."),
                    io.Combo.Input("mode", options=["all", "selected"], default="all",
                                   tooltip="all: generate every clip. selected: generate only the clips selected in the editor."),
                    io.Int.Input("fps", default=24, min=1, max=120),
                    io.Audio.Input("audio", optional=True,
                                   tooltip="Optional song or dialogue. Shown as the sound lane under the clips.")],
            outputs=[io.String.Output("shot_list"), io.Int.Output("shot_count"), io.Float.Output("end_seconds"),
                     io.Image.Output("images", is_output_list=True,
                                     tooltip="Each shot's image, in timeline order (a blank 64x64 image where a clip has none). "
                                             "A list: the next node runs once per shot."),
                     io.String.Output("prompts", is_output_list=True, tooltip="Each shot's prompt, in timeline order."),
                     io.Audio.Output("audio_clips", is_output_list=True,
                                     tooltip="The stretch of the connected audio under each shot (silence if none is connected)."),
                     io.Float.Output("start_seconds", is_output_list=True, tooltip="Each shot's start on the timeline."),
                     io.Float.Output("duration_seconds", is_output_list=True, tooltip="Each shot's length.")])

    @classmethod
    def execute(cls, storyboard, mode, fps, audio=None):
        data = storyboard_shots(storyboard, mode, fps)
        shots = data["shots"]
        if not shots:
            raise ValueError("Apex Storyboard Editor: nothing to generate. Add image clips, or select clips when mode is 'selected'.")
        ui = {"apex_storyboard_audio": [audio_peaks(audio)]} if audio is not None else None
        return io.NodeOutput(json.dumps(data, ensure_ascii=False), data["shot_count"], data["end_seconds"],
                             [load_image(s["image"]) if s["image"] else blank_image() for s in shots],
                             [s["prompt"] for s in shots],
                             [audio_window(audio, s["start_seconds"], s["duration_seconds"]) for s in shots],
                             [s["start_seconds"] for s in shots], [s["duration_seconds"] for s in shots], ui=ui)


class ApexStoryboardShot(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="ApexStoryboardShot", display_name="Apex Storyboard Shot", category="Apex Artist/Video",
            description="Read one storyboard shot by loop index: its image, prompt, timeline start, length, track "
                        "and the stretch of audio the clip overlaps.",
            inputs=[io.String.Input("shot_list", multiline=True), io.Int.Input("index", default=0, min=0, max=2**31-1),
                    io.Audio.Input("audio", optional=True,
                                   tooltip="The same audio as the editor. The audio output is the part under this clip.")],
            outputs=[io.Image.Output("image"), io.Boolean.Output("has_image"),
                     io.Float.Output("start_seconds"), io.Float.Output("duration_seconds"), io.Int.Output("frames"),
                     io.Int.Output("track"), io.String.Output("prompt"),
                     io.Boolean.Output("is_last"), io.Audio.Output("audio")])

    @classmethod
    def execute(cls, shot_list, index, audio=None):
        shot, last = storyboard_shot(shot_list, index)
        image = load_image(shot["image"]) if shot["image"] else blank_image()
        return io.NodeOutput(image, bool(shot["image"]), shot["start_seconds"], shot["duration_seconds"], shot["frames"],
                             shot["track"], shot["prompt"], last,
                             audio_window(audio, shot["start_seconds"], shot["duration_seconds"]))
