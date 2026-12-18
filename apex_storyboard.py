"""Apex Storyboard Editor: a multitrack image storyboard whose clips are the shots to generate.

Each clip holds one image (or none), a prompt, a track, a start and a length in seconds. The board can also hold
one song clip (a file in the input folder, imported in the editor, moved and trimmed on the sound lane). The editor stores the board as
JSON in its own widget, so it travels with the workflow. Its optional per-track image sockets (images_V1, images_V2, ...,
growing as they are connected) are read only by the editor's "Get images" button, which runs just those branches and
puts each socket's pictures on its track. Nothing in it is tied to one video model: the
editor outputs every shot's image, prompt and audio as lists (downstream nodes run once per shot), plus a shot
list that Apex Storyboard Shot reads one shot at a time inside a loop.
"""
import json
import math
from functools import lru_cache
from pathlib import Path

from comfy_api.latest import io

DEFAULT_SHOT_LIMIT = 15.0
MAX_TRACKS = 16


def _number(value, name, minimum=0.0, maximum=86400.0):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"Apex Storyboard: {name} must be a number.")
    if not minimum <= value <= maximum:
        raise ValueError(f"Apex Storyboard: {name} must be between {minimum:g} and {maximum:g}.")
    return float(value)


MODES = ("green", "all")


def storyboard_shots(text, mode="green", fps=24):
    """Validate the editor JSON and return the frame-aligned shots to generate, in timeline order."""
    if type(fps) is not int or not 1 <= fps <= 120:
        raise ValueError("Apex Storyboard: fps must be a whole number from 1 to 120.")
    if mode not in MODES:
        raise ValueError("Apex Storyboard: mode must be 'green' or 'all'.")
    try:
        board = json.loads(text) if str(text or "").strip() else {"clips": []}
    except (TypeError, ValueError) as exc:
        raise ValueError("Apex Storyboard: the storyboard data is not valid JSON. Undo the last edit or clear the board.") from exc
    clips = board.get("clips") if isinstance(board, dict) else None
    if not isinstance(clips, list):
        raise ValueError("Apex Storyboard: the storyboard data has no clip list.")
    audio = board_audio(board.get("audio"))
    layout = board.get("layout")
    limit = layout.get("limit", DEFAULT_SHOT_LIMIT) if isinstance(layout, dict) else DEFAULT_SHOT_LIMIT
    limit = _number(limit, "clip limit", 0.25)
    max_frames = round(limit * fps)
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
        duration = _number(clip.get("duration", 3), f"clip {number} length", 0.0, limit)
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
        if clip.get("auto") is True and not image and not prompt.strip():
            continue  # an empty slot a template made: nothing to render until it gets a picture or a prompt
        shots.append({"id": clip_id, "track": track, "start_frame": start_frame, "frames": frames,
                      "start_seconds": start_frame / fps, "duration_seconds": frames / fps, "image": image,
                      "prompt": prompt, "render": clip.get("render", True) is not False})
    shots.sort(key=lambda s: (s["start_frame"], s["track"], s["id"]))
    for position, shot in enumerate(shots):
        shot["board_index"] = position
    chosen = [s for s in shots if mode == "all" or s["render"]]
    for shot in shots:
        del shot["render"]  # board state, not shot data: marking clips must not change the shot list
    end_frame = max((s["start_frame"] + s["frames"] for s in shots), default=0)
    return {"version": 1, "fps": fps, "mode": mode, "shot_count": len(chosen), "board_shot_count": len(shots),
            "end_seconds": end_frame / fps, "audio": audio, "shots": chosen}


def board_audio(spec):
    """The board's song clip, or None: {"file", "start" (seconds into the file), "duration" (0 = to the end of the
    file), "offset" (board time where the song clip begins)}."""
    if not spec:
        return None
    if not isinstance(spec, dict) or not isinstance(spec.get("file"), str) or not spec["file"]:
        raise ValueError("Apex Storyboard: the board's audio must name a file. Import the audio again or remove it.")
    return {"file": spec["file"], "start": _number(spec.get("start", 0), "audio start"),
            "duration": _number(spec.get("duration", 0), "audio length"),
            "offset": _number(spec.get("offset", 0), "audio position")}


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
        raise ValueError("Apex Storyboard Shot: there are no shots to render. Mark clips green, or set the editor's mode to 'all'.")
    if type(index) is not int or not 0 <= index < len(shots):
        raise ValueError(f"Apex Storyboard Shot: index {index} is outside the {len(shots)} shots.")
    return shots[index], index == len(shots) - 1


def input_path(name, kinds=("image",), label="image"):
    """Resolve a storyboard file inside ComfyUI's input folder, rejecting anything outside it or of the wrong kind."""
    import folder_paths
    root = Path(folder_paths.get_input_directory()).resolve()
    path = Path(folder_paths.get_annotated_filepath(name)).resolve()
    if root not in path.parents or not path.is_file():
        raise ValueError(f"Apex Storyboard: {label} {name!r} is not in the ComfyUI input folder.")
    if not folder_paths.filter_files_content_types([path.name], list(kinds)):
        raise ValueError(f"Apex Storyboard: {name!r} is not an {label} file.")
    return path


def image_path(name):
    return input_path(name, ("image",), "image")


@lru_cache(maxsize=2)
def _decoded_audio(path, mtime):
    from comfy_extras.nodes_audio import load
    waveform, rate = load(path)
    return waveform, rate


def load_board_audio(spec):
    """Load the board's song on board time (silence before its offset, then the trimmed part) as ComfyUI AUDIO;
    None when the board has no song."""
    if not spec:
        return None
    path = input_path(spec["file"], ("audio", "video"), "audio")
    waveform, rate = _decoded_audio(str(path), path.stat().st_mtime_ns)
    start = min(waveform.shape[-1], round(spec["start"] * rate))
    end = waveform.shape[-1] if spec["duration"] <= 0 else min(waveform.shape[-1], start + round(spec["duration"] * rate))
    import torch
    lead = torch.zeros((*waveform.shape[:-1], round(spec.get("offset", 0) * rate)), dtype=waveform.dtype)
    return {"waveform": torch.cat([lead, waveform[..., start:end]], dim=-1).unsqueeze(0), "sample_rate": rate}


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


INCOMING_FOLDER = "storyboard"


def is_fetch(storyboard):
    """True for the editor's "Get images" run: it only takes in the images input and renders nothing."""
    try:
        board = json.loads(storyboard) if str(storyboard or "").strip() else {}
    except (TypeError, ValueError):
        return False
    return isinstance(board, dict) and board.get("fetch") is True


def save_incoming_images(images):
    """Save an IMAGE batch into input/storyboard as PNG files named by their content (the same picture is saved
    once) and return the names the board uses, in batch order."""
    import hashlib
    import numpy as np
    import folder_paths
    from PIL import Image
    folder = Path(folder_paths.get_input_directory()) / INCOMING_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    names = []
    for picture in images if images is not None else []:
        array = (picture.detach().cpu().float().clamp(0, 1).numpy() * 255.0).round().astype(np.uint8)
        if array.ndim == 3 and array.shape[-1] == 1:
            array = array[..., 0]
        digest = hashlib.sha1(array.tobytes() + str(array.shape).encode()).hexdigest()[:16]
        name = f"sbin-{digest}.png"
        path = folder / name
        if not path.exists():
            temp = path.with_suffix(".tmp")
            Image.fromarray(array).save(temp, format="PNG")
            temp.replace(path)
        names.append(f"{INCOMING_FOLDER}/{name}")
    return names


def feeds_this_queue(hidden):
    """True when some node waiting in this queue reads the editor's outputs (the normal case). False when the editor
    was queued on its own. Unknown (no execution list) counts as True."""
    execution_list = getattr(hidden, "execution_list", None)
    unique_id = getattr(hidden, "unique_id", None)
    blocking = getattr(execution_list, "blocking", None)
    if not isinstance(blocking, dict) or unique_id is None:
        return True
    return bool(blocking.get(str(unique_id)) or blocking.get(unique_id))


def socket_track(name):
    """Track number of a per-track image socket: images_V2 -> 2."""
    tail = str(name).rsplit("V", 1)[-1]
    return int(tail) if tail.isdigit() and 1 <= int(tail) <= MAX_TRACKS else None


def incoming_by_track(images):
    """Save the pictures of each connected track socket: [{"track": 2, "names": [...]}, ...] in track order."""
    found = []
    for name, batch in (images or {}).items() if isinstance(images, dict) else []:
        track = socket_track(name)
        if track is not None and batch is not None:
            found.append({"track": track, "names": save_incoming_images(batch)})
    return sorted(found, key=lambda item: item["track"])


def blank_image():
    import torch
    return torch.zeros((1, 64, 64, 3), dtype=torch.float32)


class ApexStoryboardEditor(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="ApexStoryboardEditor", display_name="Apex Storyboard Editor", category="Apex Artist/Video",
            description="Arrange image clips with prompts on tracks over a song; each clip becomes one shot. Import or drop "
                        "images and the song straight into the editor, or connect images and press Get images. Works with "
                        "any model: images, prompts and audio_clips are per-shot lists (the next node runs once per shot), "
                        "or connect shot_list to Apex Storyboard Shot inside a loop.",
            inputs=[io.String.Input("storyboard", multiline=True, default='{"version": 1, "clips": []}',
                                    tooltip="Managed by the editor. Holds tracks, clips, images and selection."),
                    io.Combo.Input("mode", options=list(MODES), default="green",
                                   tooltip="green: render only clips marked green (new or marked for render); they turn yellow "
                                           "when the queue finishes. all: render every clip."),
                    io.Int.Input("fps", default=24, min=1, max=120),
                    io.Autogrow.Input("images", optional=True, template=io.Autogrow.TemplateNames(
                        io.Image.Input("image", optional=True, lazy=True,
                                       tooltip="Pictures for this track. Only the editor's Get images button reads them "
                                               "(it runs just this branch); normal renders never run it."),
                        names=[f"images_V{track}" for track in range(1, MAX_TRACKS + 1)], min=3))],
            hidden=[io.Hidden.unique_id, io.Hidden.execution_list],
            is_output_node=True,
            outputs=[io.String.Output("shot_list"), io.Int.Output("shot_count"), io.Float.Output("end_seconds"),
                     io.Image.Output("images", is_output_list=True,
                                     tooltip="Each shot's image, in timeline order (a blank 64x64 image where a clip has none). "
                                             "A list: the next node runs once per shot."),
                     io.String.Output("prompts", is_output_list=True, tooltip="Each shot's prompt, in timeline order."),
                     io.Audio.Output("audio_clips", is_output_list=True,
                                     tooltip="The stretch of the board's song under each shot (silence if the board has no song)."),
                     io.Float.Output("start_seconds", is_output_list=True, tooltip="Each shot's start on the timeline."),
                     io.Float.Output("duration_seconds", is_output_list=True, tooltip="Each shot's length."),
                     io.Audio.Output("audio", tooltip="The board's song (trimmed), e.g. for the Timeline Editor's audio. "
                                                      "Silent when the board has no song.")])

    @classmethod
    def check_lazy_status(cls, storyboard, mode, fps, images=None):
        if not is_fetch(storyboard):
            return []
        # Lazy check values arrive as (value, input key); ask for every connected track socket not yet evaluated.
        sockets = images[0] if isinstance(images, tuple) else images
        needed = []
        for name, entry in (sockets or {}).items() if isinstance(sockets, dict) else []:
            value, key = entry if isinstance(entry, tuple) and len(entry) == 2 else (entry, f"images.{name}")
            if value is None:
                needed.append(key)
        return needed

    @classmethod
    def execute(cls, storyboard, mode, fps, images=None):
        if is_fetch(storyboard):
            # Get images: save each track socket's pictures and render nothing (no shots, so no clip turns yellow).
            names = incoming_by_track(images)
            empty = {"version": 1, "fps": fps, "mode": mode, "shot_count": 0, "board_shot_count": 0,
                     "end_seconds": 0.0, "audio": None, "shots": []}
            return io.NodeOutput(json.dumps(empty), 0, 0.0, [], [], [], [], [], audio_window(None, 0, 1 / fps),
                                 ui={"apex_storyboard_images": names})
        if not feeds_this_queue(getattr(cls, "hidden", None)):
            # Queued on its own (e.g. "run selected output node"): nothing would render, so mark nothing rendered.
            raise ValueError("Apex Storyboard Editor: nothing connected to it runs in this queue. Queue the whole workflow "
                             "to render, or press Get images to take in pictures.")
        data = storyboard_shots(storyboard, mode, fps)
        audio = load_board_audio(data["audio"])
        shots = data["shots"]
        if not shots:
            raise ValueError("Apex Storyboard Editor: nothing to render. Mark clips green (click a clip's dot or press R), "
                             "or set mode to 'all'.")
        return io.NodeOutput(json.dumps(data, ensure_ascii=False), data["shot_count"], data["end_seconds"],
                             [load_image(s["image"]) if s["image"] else blank_image() for s in shots],
                             [s["prompt"] for s in shots],
                             [audio_window(audio, s["start_seconds"], s["duration_seconds"]) for s in shots],
                             [s["start_seconds"] for s in shots], [s["duration_seconds"] for s in shots],
                             audio if audio is not None else audio_window(None, 0, max(data["end_seconds"], 1 / fps)),
                             ui={"apex_storyboard_rendering": [s["id"] for s in shots]})


class ApexStoryboardShot(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="ApexStoryboardShot", display_name="Apex Storyboard Shot", category="Apex Artist/Video",
            description="Read one storyboard shot by loop index: its image, prompt, timeline start, length, track "
                        "and the stretch of audio the clip overlaps.",
            inputs=[io.String.Input("shot_list", force_input=True, tooltip="Connect the Apex Storyboard Editor's shot_list."),
                    io.Int.Input("index", default=0, min=0, max=2**31-1, tooltip="Connect a loop index (0 = first shot).")],
            outputs=[io.Image.Output("image"), io.Boolean.Output("has_image"),
                     io.Float.Output("start_seconds"), io.Float.Output("duration_seconds"), io.Int.Output("frames"),
                     io.Int.Output("track"), io.String.Output("prompt"),
                     io.Boolean.Output("is_last"), io.Audio.Output("audio")])

    @classmethod
    def execute(cls, shot_list, index):
        shot, last = storyboard_shot(shot_list, index)
        audio = load_board_audio(_parsed(shot_list).get("audio"))
        image = load_image(shot["image"]) if shot["image"] else blank_image()
        return io.NodeOutput(image, bool(shot["image"]), shot["start_seconds"], shot["duration_seconds"], shot["frames"],
                             shot["track"], shot["prompt"], last,
                             audio_window(audio, shot["start_seconds"], shot["duration_seconds"]))
