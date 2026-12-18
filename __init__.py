# SPDX-License-Identifier: GPL-3.0-only
# Copyright (c) 2026 ApexArtist
NODE_VERSION = "2.9.0"

from .apex_depth_to_normal import ApexDepthToNormal
from .apex_layer_blend import ApexLayerBlend
from .apex_blur import ApexBlur
from .apex_sharpen import ApexSharpen
from .apex_prompt import ApexPromptPreset
from .apex_character_prompt import ApexCharacterPrompt
from .apex_lora_loader import ApexLoraLoader
from .apex_hdri_viewer import ApexHDRIViewer
from .apex_json_node import ApexJSON
from .apex_timeline import ApexTimelineEditor
from .apex_timeline_cut_window import ApexTimelineCutWindow
from .apex_audio import ApexAudio
from .apex_optional_images import ApexOptionalImages
from .apex_audio_lyrics import ApexAudioLyrics
from .apex_memory_cleanup import ApexMemoryCleanup
from .apex_music_video_plan import ApexMusicVideoCutawayBrief, ApexMusicVideoPlan, ApexMusicVideoShot
from .apex_compare import ApexCompare
from .apex_storyboard import ApexStoryboardEditor, ApexStoryboardShot
try:
    from .apex_codecopsd import ApexCodecOPSDReference
except ImportError as error:  # needs a ComfyUI with MiniMax H3; the other nodes still load without it
    ApexCodecOPSDReference = None
    print(f"Warning: the Apex CodecOPSD node is unavailable in this ComfyUI version: {error}")

# Import API servers to initialize routes
try:
    from . import apex_character_prompt_api
except ImportError:
    print("Warning: Could not import apex_character_prompt_api")

try:
    from . import apex_prompt_api
except ImportError:
    print("Warning: Could not import apex_prompt_api")

try:
    from . import apex_lora_api
except ImportError:
    print("Warning: Could not import apex_lora_api")

try:
    from . import apex_prompt_lens_api
except ImportError:
    print("Warning: Could not import apex_prompt_lens_api")

try:
    from . import apex_hdri_preview_api
except ImportError:
    print("Warning: Could not import apex_hdri_preview_api")

try:
    from . import apex_timeline_api
except ImportError:
    print("Warning: Could not import apex_timeline_api")

try:
    from . import apex_audio_api
except ImportError:
    print("Warning: Could not import apex_audio_api")

NODE_CLASS_MAPPINGS = {
    "ApexDepthToNormal": ApexDepthToNormal,
    "ApexLayerBlend": ApexLayerBlend,
    "ApexBlur": ApexBlur,
    "ApexSharpen": ApexSharpen,
    "ApexPromptPreset": ApexPromptPreset,
    "ApexCharacterPrompt": ApexCharacterPrompt,
    "ApexLoraLoader": ApexLoraLoader,
    "ApexHDRIViewer": ApexHDRIViewer,
    "ApexJSON": ApexJSON,
    "ApexTimelineEditor": ApexTimelineEditor,
    "ApexTimelineCutWindow": ApexTimelineCutWindow,
    "ApexAudio": ApexAudio,
    "ApexOptionalImages": ApexOptionalImages,
    "ApexAudioLyrics": ApexAudioLyrics,
    "ApexMemoryCleanup": ApexMemoryCleanup,
    "ApexMusicVideoPlan": ApexMusicVideoPlan,
    "ApexMusicVideoShot": ApexMusicVideoShot,
    "ApexMusicVideoCutawayBrief": ApexMusicVideoCutawayBrief,
    "ApexCompare": ApexCompare,
    "ApexStoryboardEditor": ApexStoryboardEditor,
    "ApexStoryboardShot": ApexStoryboardShot,
    "ApexCodecOPSDReference": ApexCodecOPSDReference,
}
NODE_CLASS_MAPPINGS = {name: node for name, node in NODE_CLASS_MAPPINGS.items() if node is not None}

NODE_DISPLAY_NAME_MAPPINGS = {
    "ApexDepthToNormal": "Apex Depth to Normal",
    "ApexLayerBlend": "Apex Layer Blend",
    "ApexBlur": "Apex Blur",
    "ApexSharpen": "Apex Sharpen",
    "ApexPromptPreset": "Apex Prompt",
    "ApexCharacterPrompt": "Apex Character Prompt",
    "ApexLoraLoader": "Apex LoRA Loader",
    "ApexHDRIViewer": "Apex HDRI Viewer",
    "ApexJSON": "Apex JSON Lookup",
    "ApexTimelineEditor": "Apex Timeline Editor",
    "ApexTimelineCutWindow": "Apex V1 Cut Window",
    "ApexAudio": "Apex Audio",
    "ApexOptionalImages": "Apex Optional Images",
    "ApexAudioLyrics": "Apex Audio Lyrics",
    "ApexMemoryCleanup": "Apex Memory Cleanup",
    "ApexMusicVideoPlan": "Apex Music Video Plan",
    "ApexMusicVideoShot": "Apex Music Video Shot",
    "ApexMusicVideoCutawayBrief": "Apex Music Video Cutaway Brief",
    "ApexCompare": "Apex Compare",
    "ApexStoryboardEditor": "Apex Storyboard Editor",
    "ApexStoryboardShot": "Apex Storyboard Shot",
    "ApexCodecOPSDReference": "Apex CodecOPSD",
}

WEB_DIRECTORY = "./web"

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
