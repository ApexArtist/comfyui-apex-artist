# Changelog

## Unreleased local development

## 2.9.0 - 2026-12-18

- Removed the bundled lens JPEGs. The 43 camera lens presets remain available in Apex Prompt.

- Removed the optional PromptRelay compatibility patch and its installer. Existing PromptRelay installations are unaffected.

- Changed the Apex Artist software distribution to GPL-3.0-only, including Apex CodecOPSD. Earlier MIT grants remain in effect. See NOTICE.md for attribution and separate terms.

- New Apex CodecOPSD (`ApexCodecOPSDReference`, V3): faster MiniMax H3 reference to video, an independent implementation of CodecOPSD (arXiv:2611.31184). It wraps ComfyUI's own H3 reference node, marks redundant reference tokens from an x264 re-encode (PyAV, no new dependency), and patches the model to skip them with the CodecOPSD LoRA applied to the reference tokens only. Use any sampler after it; works with Model Sparse Attention before it. The LoRA is a separate download. Masks approximate the authors' patched-FFmpeg reader.

- Updated the music loop adapter for ComfyUI caches shared across prompts.

### Validation

- Passed 157 Python tests, 33 JavaScript tests, the character preset check and frontend syntax checks in an isolated source copy. The lens API returned all 43 presets without the image folders.
- Tested the local Apex CodecOPSD node on a ten-second MiniMax H3 environment edit with synchronized reference audio. Movement can differ from the original.
- A clean Manager installation, registry activation and a full UI regression pass remain unverified.

## 2.8.1 - 2026-12-18

- Storyboard Editor seeks on clicks in empty tracks and clips. Pointer positioning follows canvas zoom for scrubbing, moving and trimming.
- Storyboard Editor and Storyboard Shot use the board's clip limit. Older boards default to 15 seconds.

### Validation

- Tested the same storyboard files in the local sandbox with a six-second v28 workflow. Verified ruler, clip, lane and waveform clicks at 56% zoom and V1/V3 placement.
- All 33 JavaScript tests and the preset check passed. Of 144 Python tests, 117 passed and 27 encountered read-only ComfyUI cache properties. The same 27 errors occurred on 2.8.0.
- The isolated release has not been installed from Manager or tested in a full-song render.

## 2.8.0 - 2026-12-07

- Storyboard Editor: music-video templates (Performance, Story, Alternating, Fast cuts) that lay the board out over the song and rearrange live as settings change; pictures and prompts keep their order, manual edits switch to Custom, and Undo (Ctrl+Z) reverses a layout change. Rendered clips that a layout would move ask first.
- Storyboard Editor: clip length range with seeded Random and 🎲 reroll; new clips use it (3 s by default, as before). Cut on beat (on by default) with tempo detected from the song or typed as BPM; lengths snap to fps.
- Storyboard Editor: optional per-track image sockets (`images_V1`..., three by default, growing like the Timeline Editor's tracks; lazy) and a Get images button that runs only those branches (ComfyUI partial execution), saves the pictures to `input/storyboard/` and puts each socket's pictures on its track. Fill empty (default) skips pictures already on the board; Replace swaps only pictures that came from that socket. The editor is now an output node so it can run alone; widgets and outputs are unchanged.
- Storyboard Editor: empty slots made by a template are skipped when rendering until they get a picture or a prompt.
- Storyboard clips turn yellow as soon as the Timeline Editor saves them, instead of when the whole queue finishes. A stopped or failed queue keeps the clips that were already saved yellow. The Timeline reports each clip it places at a requested time (`apex_timeline_placed` UI output); workflows without a Timeline Editor still mark clips when the queue succeeds.

### Validation

- Passed 143 Python and 31 frontend tests, syntax checks for all 19 frontend modules, preset synchronization and aligned five-file versions.
- Live checks in ComfyUI 0.46.0 (Minimax H3 Music Video workflow): templates, length range, Random/reroll, Cut on beat (detected 131 BPM), typed BPM and Undo in the editor; Get images filled V1 and V2 from per-track sockets, skipped pictures already on the board and replaced on V2; a two-clip render turned the first clip yellow while the queue was still running and ended in success. Clean Manager installation and other GPUs or core versions were not tested.

## 2.7.0 - 2026-12-05

- Apex Timeline Editor opens the project named by a linked Project name box (through reroutes and primitive string nodes) on load, Reload and when the box changes, instead of the stale stored name.
- New Apex Storyboard Editor: a multitrack board of image clips (drop images, 3 s default, drag edges to set 0.25-15 s, snap, zoom, select). A prompt panel gives the selected clip the prompt sent to the video model, and a sound lane shows the linked audio with the selected clip's part highlighted and playable (Space). Each clip's track, start and length become one shot; mode `selected` regenerates only the selected clips. Engine-neutral: music videos, cinematics, any loop.
- Apex Storyboard Editor is model-neutral: no lip-sync role on clips (old boards still load; the field is ignored). New list outputs `images`, `prompts`, `audio_clips`, `start_seconds` and `duration_seconds` give every shot to any model without a loop. A playhead with Play/Pause (Space), Home/End, ruler scrubbing and a preview monitor plays the board with its audio.
- Apex Storyboard Editor has no input sockets: import or drop the song into the editor (+ Audio). The song is a clip on the sound lane: drag to move it, drag its edges to trim, right-click to replace or remove. A new `audio` output gives the song on board time (e.g. for the Timeline Editor). Apex Storyboard Shot reads the song from the shot list, so it has no audio input, and its `shot_list` is a socket instead of a text box.
- Apex Storyboard Editor marks render state on each clip: green = render next queue (new, edited, moved or resized clips, or marked with the dot, R or the menu), yellow = rendered (set automatically when the queue succeeds). Mode is now `green` (default, renders only green clips) or `all`. Selection shows as a white outline.
- Apex Storyboard Editor reads ComfyUI's queue history to turn clips yellow, so a queue from any browser tab, or one that finished while the workflow was closed, marks the clips it rendered unchanged. The board remembers the last queue it took in, so a clip marked green again by hand stays green. A run of another workflow whose editor has the same node id no longer marks the board as edited, and a queue that finishes while the history is being read is picked up by a second read.
- Apex Storyboard Editor lanes run from the highest track at the top down to V1, matching the Timeline Editor.
- Apex Timeline Editor: a clip placed exactly where another starts on the same track replaces it, and the old take goes to the bin, so re-rendering storyboard clips swaps them in place.
- New Apex Storyboard Shot: reads one storyboard shot by loop index (image, prompt, start and length in seconds, frames, track, is_last, and the clip's stretch of the audio) to feed generation and the Timeline Editor's placement_start.

### Validation

- Passed 136 Python and 22 frontend tests, syntax checks for all 19 frontend modules, preset synchronization and aligned five-file versions.
- Live check: a 40-second, nine-clip storyboard music video (Minimax H3 Music Video workflow) rendered end to end in ComfyUI 0.46.0, and the Timeline Editor placed every clip at its storyboard start and track. Clean Manager installation and other GPUs or core versions were not tested.

## 2.6.6 - 2026-11-23

- Add sequential shuffled music-video planning, an optional opening role, and short-tail merging.
- Add Apex Music Video Shot and Apex Music Video Cutaway Brief for per-shot timing and cutaway direction.
- Fix scoped music-loop cache keys under RAM-pressure eviction.
- Add Apex Compare, an interactive A/B wipe with editable overlays and original image outputs.

Validation: 117 Python and 9 frontend tests passed. Live ComfyUI smoke testing and clean-install verification are pending.

## 2.6.5 - 2026-11-13

- Append a filename output to Apex Audio for stable audio-derived project names. Existing output positions and connected-audio priority remain unchanged; connected audio returns an empty filename.
- Add Apex Memory Cleanup as an explicit post-save boundary. Release completed outputs while preserving pending readers, shared preparation, carried values and explicitly cached iterations; model unloading remains optional and off by default.
- Add Apex Music Video Plan with independent frame-aligned B/C-roll offsets and gaps, optional-reference checks, song-end trimming and clear validation errors before generation.
- Bound cache-key ancestry for this plan's uncached native render loop. Preserve ordinary ComfyUI caching and fail clearly when its private cache layout is unsupported; no core files or launch flags are changed.
- Correct legacy V1 cut-window handling for visible overlaps, gaps, cross-clip B-roll and zero-frame tails. Color timeline buttons by action and playback state.
- Register both added nodes and align all five version declarations. No experimental H3 tiled upscale node, clear-on-start toggle, personal workflow or media is included in this release.

### Validation

- Passed 102 Python regressions, eight frontend regressions, syntax checks for 42 Python files, four JSON files, one TOML file and15 frontend modules, preset synchronization, and aligned five-file version/sixteen-node registration checks.
- No new song/video generation, user-server restart or clean Manager installation was performed for this source release. Runtime behavior on other core versions and GPU configurations is not guaranteed by these checks.


## 2.6.4 - 2026-11-06

- Add opt-in strict parsing, JSON Schema validation and JSON-safe scalar output to the existing Apex JSON Lookup node. Preserve the original input order, two-input calls, registrations and lenient defaults.
- Accept complete fenced JSON without truncating nested objects. Strict handoffs fail clearly on malformed data, missing paths, duplicate keys, non-finite numbers and schema violations. Schema references remain local; no external retrieval is performed.
- Declare the schema-validation dependency consistently in installation metadata. No new node type or production workflow/media is included in the package.

### Validation

- Passed 50 Python regressions plus aligned dependency/version/registration and syntax checks. Separate model-free workflow tests cover strict story/beat/script handoffs, JSON escaping, lazy resume checks and native loop expansion for 5- and 30-minute schedules. No generated film or language-model output was tested for this release.

## 2.6.3 - 2026-11-04

- After a successful timeline capture in an uncached native loop, release completed upstream clip results that have no pending consumers. Preserve shared cache entries, carried values, explicitly cached iterations and standalone timelines. Keep the default ComfyUI cache mode, existing node sockets and workflow settings.

### Validation

- Reproduced retention of all 12 completed frame batches before the fix. With the fix and default RAM-pressure caching, only the current batch stays live and none remain after export. The real Apex timeline saves 12 ordered two-second test clips and exports 24 seconds at 24 fps. Shared preparation runs once.
- Passed 34 Python regressions, eight frontend regressions and aligned metadata/syntax checks. Verified the same 12-clip export with aligned 24-second audio and identical decoded video pixels.
- CPU memory/capture/export regressions are model-free; this release does not claim a full LTX song render or clean Manager installation.

## 2.6.2 - 2026-11-03

- Let Apex Audio Lyrics download missing official Whisper Turbo files on first transcription. Add a download toggle, reuse complete local models without network access, repair partial processor assets and preserve previous widget positions.

### Validation

- Passed 26 Python regressions, eight frontend regressions, metadata/syntax checks and preset synchronization. Verified an official processor-file download and local loading; complete installed model files bypassed the downloader. Full model weights were not downloaded again.
- No new music-video render, production restart or clean Manager installation was performed.

## 2.6.1 - 2026-11-03

- Repair Apex Optional Images sockets after loading, cloning and connection changes. Keep one empty socket, restore numeric order past ten inputs and preserve connected image sources through native node APIs.
- Add portable socket-repair regressions and verify growth to 17 images, reload, middle disconnection and source replacement in the actual frontend.

### Validation

- Passed 21 Python regressions, eight frontend regressions, preset synchronization and metadata/syntax checks. The real frontend grew to 17 images and preserved source order after reload, middle removal and replacement. No new GPU render was needed for this frontend-only fix.

## 2.6.0 - 2026-11-03

- Assemble timeline cuts on a constant frame grid with disk-backed FFmpeg segments, avoiding native list-remux timestamp gaps after trimmed B/C cuts. Mixed audio stays aligned; muted timelines stay silent.

- Supply an explicit LTX 2.5 compatibility patch for separately installed PromptRelay, including Gemma 4 token alignment and scoped guide/mask cleanup.

- Register Apex Audio Lyrics and Apex Optional Images for music-video workflows. Whisper controls use local files and keep prior widget positions.
- Add independent timeline project Save/Open, grid/playhead snapping and the widget-width correction. Preserve the existing cut-window and multi-output export fixes.
- Add portable registration, optional-input, lyric override, path, cut-window and snapshot regressions.

### Validation

- Passed 21 Python regressions, four frontend export tests and preset synchronization. All fourteen node registrations match metadata.
- Sandbox music-video tests completed a 60-second first-frame baseline with all 16 clips and a separate 20-second restored PromptRelay test with singer, instrument and candid branches. The corrected baseline export passed 25 visible-interval and 75 boundary comparisons; the restored native export passed six interval and 17 boundary comparisons, with uniform 24 fps timestamps and aligned audio.
- Native frontend loading and Whisper parameter serialization passed. Timeline sliders and the width callback passed an isolated mounted-editor check; full canvas interaction, clean installation, unrelated-node smoke tests and Manager installation were not repeated for this release.
- Generated camera framing and band identities remain imperfect: the restored test widens too far and briefly duplicates a guitarist. No listening or exact lyric/lip-sync verification was performed. Whisper output remains an editable draft.

## 2.5.0 - 2026-10-23

### Added

- Apex V1 Cut Window reads actual saved V1 joins and returns frame-aligned start, duration, cut position and join count. Use the same start for B-roll audio cropping and placement; edited joins are read on each execution.

### Fixed

- Timeline Export now queues all connected save/combine outputs instead of selecting only the first. Saved-timeline exports still bypass generation loops and preserve each output's encoding settings.

### Validation

- The 80-second music-video run completed with four 20-second main clips and three 5-second B-roll windows covering the joins at 20, 40 and 60 seconds. Both native Save Video nodes saved 80-second outputs; measured audio placement offset was 0 ms. The owner confirmed playback and sync. These runs used workflow routing through End Loop; that connection change is not a custom-node code change.
- Passed: 13 Python regressions, including 5 cut-window tests; 4 frontend export tests; character preset synchronization; Python/JSON/TOML/YAML parsing; frontend syntax; all five version fields and twelve-node metadata consistency. Clean-install and unrelated-node browser smoke tests are not repeated for this release.

## 2.4.0 — 2026-10-23

### Added

- Apex Audio: file or standard AUDIO input, waveform selection, sample-based trimming, 0–200% gain, selection preview and metadata outputs.
- Apex Timeline Editor: embedded video/audio tracks, native VIDEO inputs, append/start/offset placement, thumbnails, linked external clips, trims, split, persistent undo/redo, gain, fades, snapping, scrubbing and missing-source relinking. Standard VIDEO/IMAGE/AUDIO/FPS outputs connect to downstream save/combine nodes; no separate Timeline Render node is registered.

### Fixed

- Depth Blur covers the full depth range; fractional motion/sharpen radii keep image dimensions; half-precision filters use safe computation; RGBA depth produces RGB normals. Dissolve follows opacity and zero-strength Multi Scale Sharpen preserves brightness.
- Blur, blend and LoRA failures report errors instead of silently passing inputs through.
- Character presets use validated atomic user-folder saves with revision conflicts. The manager preserves failed-save drafts and rejects accidental name collisions; missing selections fail explicitly. Character API writes now require the read response's ETag in If-Match.
- LoRA browsing supports all configured roots, prevents stale previews and refreshes changed thumbnails. HDRI views reuse unchanged frames; heavy preview/scan work runs off the event loop.
- Saved timeline exports prune unused input loaders. Clear video cache removes regenerable MP4s only with an idle queue and preserves source media.

### Requirements and upgrade

- Python 3.10+ and ComfyUI 0.42.1+ are the declared tested minimums. Explicit extra requirements are opencv-python>=4.8.0 and aiofiles>=23.2.1. Timeline uses FFmpeg on PATH.
- Restart ComfyUI and hard-refresh the browser. Back up custom libraries before updating. Character edits now live under the configured user directory at apex_artist/character_presets.json; existing bundled edits seed the first user save. Timeline projects persist under the configured output directory at Apex/timelines.

### Validation

- Passed: 71 targeted CPU checks, eight portable regressions, isolated API/browser checks, all eleven node schemas, twenty-seed character-output compatibility, a five-second CPU export at 24 FPS and native loops for 6, 25.25 and 60 seconds with exact audio crops and placement.
- Loop checks used CPU placeholder frames, not AI sampling. No GPU render was run. Owner live smoke testing and a clean installation remain unverified; these results do not establish complete release readiness.
- Documentation and release metadata were consolidated. The owner authorized the 2.4.0 commit, release tag and publication on 2026-10-23.

## 2.3.0 — 2026-09-24

First published release of the 2.x line. It covers everything prepared since v2.1.3, including the 2.2.0 work that was prepared locally on 2026-09-21 and never published.

### Added
- Apex Prompt: new **Apex Color** category with 68 bundled standard and industry colour-grade presets (natural, vibrant, pastel, tonal and graphic treatments, film-stock emulations, cinema DI looks, vintage media, plus an explicit Monochrome Noir opt-in) and a sixth `color_text` output. The `color_preset` dropdown is appended last so saved workflows keep their widget values, and the combined prompt now orders input → environment → lighting → style → color → camera lens.
- Apex Character Prompt: 12 categories, 221 bundled presets, deterministic weighted selection, 13 text outputs, and optional leading free-text input.
- Separate installation-shared user prompt library with atomic writes, revision conflict detection, import/export, and live dropdown refresh. Bundled factory presets remain read-only.
- Regression coverage for core image processing, prompt storage/API/UI, character prompts, and HDRI socket previews (added for 2.2.0, removed from the repository on 2026-09-23 as dev-only material; recoverable from git history).

### Changed
- Prompt Save/Manage dialogs: prefilled drafts, inline validation, Save & Use, grouped and paginated search results, delete confirmation/undo, and sticky top-right Close controls.
- Gaussian blur uses separable convolution; masks follow the image device and dtype.
- Release metadata now lists all nine registered nodes and matches the declared OpenCV dependency.
- Consolidated project documentation; version metadata unified at 2.3.0 for this release.

### Fixed
- Prompt presets no longer push images toward black and white: 29 zero-colour entries — all 8 Apex Style and all 21 Apex Lighting presets that carried no colour vocabulary — now state a colour/palette anchor, and the two within that set that explicitly demanded monochrome (`Film Noir Classic`, `Film Noir Shadow`) keep their noir mood in full colour. `Photorealistic`, which had lost its "true-to-life colors" clause when the JSON library was expanded, is restored. The six matching built-in defaults in `apex_prompt.py` were mirrored so a regenerated JSON keeps the anchors. Monochrome wording in a full Random draw drops from 8.51% to 3.54%; `Noir Detective Office` and `Lightning Storm Flash` intentionally keep their wording for now.
- HDRI preview uses separate source panorama metadata rather than projected output images; fixes back-view yaw, preview lifetime, stale loads, exposure, lens, and aspect handling.
- LoRA API path checks compare resolved directory components, including thumbnail boundaries.
- LoRA loader explicitly imports comfy.sd; lens API reads defaults without instantiating prompt state.

### Upgrade notes
- Restart ComfyUI and hard-refresh the browser.
- Back up customized bundled preset JSON before updating. Prompt user presets are stored under ComfyUI's configured user directory; export user presets alongside workflows that reference them.
- Added character presets change the weighted Random pool; named selections are unaffected.
- Apex Prompt gained a sixth output and a colour dropdown: restart ComfyUI and hard-refresh the browser. Existing workflows keep their selections, links and widget values; the colour grade defaults to `Disabled`.
- The character preset API still edits its extension-local JSON; it does not yet use the prompt user-store design.

### Validation and remaining checks
- Passed: 7 core tests, 10 prompt store/API tests, 6 HDRI backend tests, 105 character checks, character JSON synchronization, prompt frontend harness, 11 HDRI frontend checks, and frontend syntax checks.
- 2026-09-24 release verification (automated, run against the real store and node with a stubbed `folder_paths`): version consistency across all five version files; character preset store in sync (221 presets); `prompt_presets.json` re-parses with Environment 70 / Lighting 50 / Style 36 / Camera Lens 43 / Color 68; legacy four-category user libraries still load and user saves into the new category succeed; the Apex Prompt dropdowns list every preset and `combine_prompts` returns six values with the colour text placed after the look; `node --check` passes for all four frontend files; every `apex_*.py` and `__init__.py` parses; `manifest.json` and `custom_nodes.json` parse. Real-browser smoke tests and clean-install validation remain pending; automated checks do not establish full release readiness.
- The legacy diagnostics (`scripts/test_ground_height_visual.py`, `scripts/test_hdri_viewer_preview.mjs`, `scripts/check_model_options.py`) and the whole development test suite were removed from `scripts/` on 2026-09-23 — nothing there is required for ComfyUI to run the pack, and every deleted file remains recoverable from git history. `scripts/generate_character_presets.py` is kept because `apex_character_prompt.py` names it as the regeneration path for `character_presets.json`. The checks listed above all passed before removal.
- The existing GitHub workflow publishes to the registry when a push to main changes pyproject.toml; the 2.3.0 release push therefore published this version rather than acting as a backup. GitHub Actions run #29 (https://github.com/ApexArtist/comfyui-apex-artist/actions/runs/35989797563) completed with `success` on 2026-09-24 and created registry version 2.3.0 (createdAt 10:53:22Z; `NodeVersionStatusPending` at first verification, activation follows).
