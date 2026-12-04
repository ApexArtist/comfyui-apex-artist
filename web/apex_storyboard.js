import { app } from "../../../scripts/app.js";
import { api } from "../../../scripts/api.js";
import { DEFAULT_SECONDS, MAX_TRACKS, MAX_SECONDS, addClip, boardEnd, clampDuration, clipAt, computePeaks,
    emptyBoard, imageUrlParts, newId, orderedClips, overlapping, parseBoard, round, serializeBoard, snapTime, songSpan,
    trackEnd } from "./apex_storyboard_model.js";

const LANE = 64, RULER = 22, HEADER = 112, AUDIO = 56, SNAP_PX = 15, UPLOAD_FOLDER = "storyboard";
let audioContext = null;
function audioCtx() {
    audioContext ??= new (window.AudioContext || window.webkitAudioContext)();
    return audioContext;
}

const STYLE = `
.apex-sb{display:flex;flex-direction:column;gap:6px;width:100%;height:100%;box-sizing:border-box;padding:6px;
  background:#16181d;color:#d9dde6;font:12px/1.3 system-ui,sans-serif;border-radius:6px;outline:none;user-select:none}
.apex-sb-bar{display:flex;flex-wrap:wrap;gap:4px;align-items:center}
.apex-sb-bar button{background:#2a2f3a;color:#e6e9f0;border:1px solid #3a4150;border-radius:4px;padding:3px 8px;cursor:pointer}
.apex-sb-bar button:hover{background:#353c4a}.apex-sb-bar button.on{background:#2f5d8a;border-color:#4a86c0}
.apex-sb-status{margin-left:auto;color:#9aa3b5;white-space:nowrap}
.apex-sb-main{flex:1;display:flex;min-height:0;border:1px solid #2c313c;border-radius:4px;overflow:hidden}
.apex-sb-heads{flex:0 0 ${HEADER}px;background:#1c1f26;border-right:1px solid #2c313c;padding-top:${RULER}px}
.apex-sb-head{height:${LANE}px;box-sizing:border-box;border-bottom:1px solid #262a33;padding:6px;display:flex;flex-direction:column;justify-content:center;gap:2px}
.apex-sb-head b{font-size:13px}.apex-sb-head span{color:#8e97a8;font-size:11px}
.apex-sb-scroll{flex:1;overflow:auto;position:relative}
.apex-sb-ruler{position:sticky;top:0;height:${RULER}px;background:#1c1f26;border-bottom:1px solid #2c313c;z-index:3;cursor:col-resize}
.apex-sb-playhead{position:absolute;top:0;left:0;width:2px;margin-left:-1px;background:#ff5a5a;z-index:5;pointer-events:none}
.apex-sb-playhead::before{content:"";position:absolute;top:0;left:-5px;border:6px solid transparent;border-top:8px solid #ff5a5a}
.apex-sb-time{font-variant-numeric:tabular-nums;color:#e6e9f0;min-width:92px;padding:0 4px}
.apex-sb-bar button.play{min-width:64px}
.apex-sb-tick{position:absolute;top:0;height:100%;border-left:1px solid #3a4150;color:#8e97a8;font-size:10px;padding-left:3px;box-sizing:border-box}
.apex-sb-tick.minor{height:35%;top:65%;border-left-color:#2c313c}
.apex-sb-lane{position:relative;height:${LANE}px;border-bottom:1px solid #262a33;box-sizing:border-box}
.apex-sb-lane:nth-child(odd){background:#181b21}.apex-sb-lane.drop{background:#203047}
.apex-sb-clip{position:absolute;top:4px;height:${LANE - 9}px;box-sizing:border-box;border:1px solid #4a5263;border-radius:4px;
  background:#2b3240 repeat-x;background-size:auto 100%;overflow:hidden;cursor:grab}
.apex-sb-clip.todo{border:2px solid #3ecf6e}.apex-sb-clip.done{border:2px solid #f0b429}
.apex-sb-clip.sel{box-shadow:0 0 0 2px #ffffff,0 0 0 3px #000}
.apex-sb-clip.warn{border-color:#e5484d}
.apex-sb-clip .dot{position:absolute;right:3px;bottom:3px;width:11px;height:11px;border-radius:50%;border:1px solid #000;cursor:pointer}
.apex-sb-clip.todo .dot{background:#3ecf6e}.apex-sb-clip.done .dot{background:#f0b429}
.apex-sb-clip .lbl{position:absolute;left:3px;top:2px;right:3px;background:rgba(0,0,0,.62);border-radius:3px;padding:0 4px;
  font-size:10px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;pointer-events:none}
.apex-sb-clip .h{position:absolute;top:0;bottom:0;width:7px;cursor:ew-resize}.apex-sb-clip .h.l{left:0}.apex-sb-clip .h.r{right:0}
.apex-sb-menu{position:fixed;z-index:10000;background:#232731;border:1px solid #3a4150;border-radius:5px;padding:4px;min-width:170px;
  font:12px system-ui,sans-serif;color:#e6e9f0;box-shadow:0 6px 20px rgba(0,0,0,.5)}
.apex-sb-menu div{padding:5px 8px;border-radius:3px;cursor:pointer}.apex-sb-menu div:hover{background:#2f5d8a}
.apex-sb-menu hr{border:0;border-top:1px solid #3a4150;margin:3px 0}
.apex-sb-hint{color:#7d8698;font-size:11px}
.apex-sb-inspect{flex:0 0 auto;display:flex;gap:8px;align-items:stretch;border:1px solid #2c313c;border-radius:4px;padding:6px;background:#1c1f26;min-height:110px}
.apex-sb-monitor{position:relative;flex:0 0 auto;width:192px;height:108px;background:#000;border-radius:3px;overflow:hidden}
.apex-sb-monitor img{width:100%;height:100%;object-fit:contain;display:block}
.apex-sb-monitor .cap{position:absolute;left:0;right:0;bottom:0;padding:2px 5px;background:rgba(0,0,0,.66);font-size:10px;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.apex-sb-monitor .tc{position:absolute;left:4px;top:3px;padding:0 4px;border-radius:3px;background:rgba(0,0,0,.66);font-size:10px;font-variant-numeric:tabular-nums}
.apex-sb-monitor .gap{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:#5d6576;font-size:11px}
.apex-sb-inspect .meta{flex:0 0 150px;display:flex;flex-direction:column;gap:3px;color:#9aa3b5;font-size:11px}
.apex-sb-inspect .meta b{color:#e6e9f0;font-size:12px}
.apex-sb-inspect .meta button{background:#2a2f3a;color:#e6e9f0;border:1px solid #3a4150;border-radius:4px;padding:2px 6px;cursor:pointer;align-self:flex-start}
.apex-sb-inspect textarea{flex:1;min-height:62px;resize:vertical;background:#12141a;color:#e6e9f0;border:1px solid #3a4150;border-radius:4px;padding:5px;font:12px/1.35 system-ui,sans-serif;user-select:text}
.apex-sb-inspect textarea:disabled{opacity:.5}
.apex-sb-head.audio{height:${AUDIO}px;border-top:1px solid #2c313c;border-bottom:0}
.apex-sb-audio{position:relative;height:${AUDIO}px;background:#12151b;border-top:1px solid #2c313c}
.apex-sb-audio canvas{position:sticky;left:0;display:block}`;

function el(tag, props = {}, children = []) {
    const node = document.createElement(tag);
    Object.assign(node, props);
    for (const child of children) node.append(child);
    return node;
}

function seconds(value) {
    const total = Math.max(0, Number(value) || 0), minutes = Math.floor(total / 60);
    return `${minutes}:${(total - minutes * 60).toFixed(1).padStart(4, "0")}`;
}

function hideWidget(widget) {
    if (!widget) return;
    widget.hidden = true;
    widget.options = { ...(widget.options || {}), hidden: true };
    widget.computeSize = () => [0, -4];
    widget.draw = () => {};
    if (widget.element) widget.element.style.display = "none";
    if (widget.inputEl) widget.inputEl.style.display = "none";
}

async function uploadFile(file) {
    const form = new FormData();
    form.append("image", file);
    form.append("subfolder", UPLOAD_FOLDER);
    form.append("type", "input");
    const response = await api.fetchApi("/upload/image", { method: "POST", body: form });
    if (!response.ok) throw new Error(`Upload failed (${response.status}).`);
    const data = await response.json();
    return data.subfolder ? `${data.subfolder}/${data.name}` : data.name;
}

const IMAGE_EXT = /\.(png|jpe?g|jfif|webp|gif|bmp|tiff?|avif|heic|heif)$/i;
const AUDIO_EXT = /\.(mp3|wav|flac|ogg|oga|opus|m4a|aac|aiff?|wma|mp4|m4v|mov|webm|mkv|avi)$/i;
function isImageFile(file) { return file.type.startsWith("image/") || (!file.type && IMAGE_EXT.test(file.name)); }
function isAudioFile(file) { return file.type.startsWith("audio/") || file.type.startsWith("video/") || (!file.type && AUDIO_EXT.test(file.name)); }

function imageUrl(name) {
    return api.apiURL(`/view?${new URLSearchParams(imageUrlParts(name))}`);
}

function makeEditor(node) {
    const storyWidget = node.widgets.find(widget => widget.name === "storyboard");
    const modeWidget = node.widgets.find(widget => widget.name === "mode");
    let board = parseBoard(storyWidget?.value);
    let pps = Number(node.properties?.apexStoryboardZoom) || 40;
    let snapping = node.properties?.apexStoryboardSnap !== false;
    let drag = null, menu = null, destroyed = false;
    let sound = { key: null, peaks: [], perSecond: 40, buffer: null, fileSeconds: 0, label: "No song" };
    let songSelected = false, pendingRender = null;
    let playing = null, playhead = Math.max(0, Number(node.properties?.apexStoryboardPlayhead) || 0);

    const root = el("section", { className: "apex-sb", tabIndex: -1 });
    const status = el("span", { className: "apex-sb-status" });
    const fileInput = el("input", { type: "file", accept: "image/*", multiple: true, hidden: true });
    const audioInput = el("input", { type: "file", accept: "audio/*,video/*", hidden: true });
    const snapButton = el("button", { textContent: "Snap", title: "Snap to the grid and clip edges (S)" });
    const playButton = el("button", { className: "play", textContent: "▶ Play", title: "Play from the playhead (Space)" });
    const timeLabel = el("span", { className: "apex-sb-time" });
    const bar = el("div", { className: "apex-sb-bar" }, [
        el("button", { textContent: "⏮", title: "Playhead to the start (Home)", onclick: () => seek(0) }),
        playButton, timeLabel,
        el("button", { textContent: "+ Images", title: "Add images as 3-second clips", onclick: () => fileInput.click() }),
        el("button", { textContent: "+ Audio", title: "Import the song or sound (or drop an audio file on the board)", onclick: () => audioInput.click() }),
        el("button", { textContent: "+ Track", onclick: () => { if (board.tracks < MAX_TRACKS) { board.tracks += 1; commit(); } } }),
        el("button", { textContent: "Select all", onclick: () => { board.clips.forEach(c => { c.selected = true; }); commit(); } }),
        el("button", { textContent: "Clear selection", onclick: () => { board.clips.forEach(c => { c.selected = false; }); commit(); } }),
        el("button", { textContent: "● All green", title: "Mark every clip for render", style: "color:#3ecf6e", onclick: () => setRender(board.clips, true) }),
        el("button", { textContent: "● All done", title: "Mark every clip as rendered (yellow)", style: "color:#f0b429", onclick: () => setRender(board.clips, false) }),
        el("button", { textContent: "Delete", title: "Delete selected clips (Del)", onclick: () => deleteSelected() }),
        snapButton,
        el("span", { className: "apex-sb-hint", textContent: "Drop images on a track · drag edges to set seconds · click the ruler to move the playhead · Ctrl+wheel zoom" }),
        status, fileInput, audioInput]);
    const heads = el("div", { className: "apex-sb-heads" });
    const ruler = el("div", { className: "apex-sb-ruler" });
    const lanes = el("div");
    const canvas = el("canvas");
    const audioLane = el("div", { className: "apex-sb-audio", title: "Sound lane: drag the song to move it, drag its edges to trim. The selected clip's part is highlighted. Right-click for options." }, [canvas]);
    const playheadLine = el("div", { className: "apex-sb-playhead" });
    const scroll = el("div", { className: "apex-sb-scroll" }, [ruler, lanes, audioLane, playheadLine]);
    const monitorImage = el("img", { alt: "" });
    const monitorGap = el("div", { className: "gap", textContent: "No clip here" });
    const monitorTime = el("div", { className: "tc" });
    const monitorCaption = el("div", { className: "cap" });
    const monitor = el("div", { className: "apex-sb-monitor", title: "Preview at the playhead (the top track wins where clips stack)" },
        [monitorImage, monitorGap, monitorTime, monitorCaption]);
    const meta = el("div", { className: "meta" });
    const promptBox = el("textarea", { placeholder: "Select one clip to write its prompt.", disabled: true, spellcheck: true });
    const inspector = el("div", { className: "apex-sb-inspect" }, [monitor, meta, promptBox]);
    let monitorKey = null;
    let inspected = null;
    root.append(bar, el("div", { className: "apex-sb-main" }, [heads, scroll]), inspector);

    function renderInspector() {
        const chosen = board.clips.filter(c => c.selected);
        const clip = chosen.length === 1 ? chosen[0] : null;
        if (!clip) {
            inspected = null;
            meta.replaceChildren(el("b", { textContent: chosen.length ? `${chosen.length} clips selected` : "No clip selected" }),
                el("span", { textContent: "Click one clip to give it a prompt." }));
            promptBox.value = "";
            promptBox.disabled = true;
            promptBox.placeholder = "Select one clip to write its prompt.";
            return;
        }
        const clipPlay = el("button", { textContent: playing?.clipId === clip.id ? "■ Stop" : "▶ Play this clip",
            title: "Play just this clip with its audio", onclick: () => playing?.clipId === clip.id ? stopPlay() : play(clip.start, clip.start + clip.duration, clip.id) });
        meta.replaceChildren(el("b", { textContent: `V${clip.track} · ${seconds(clip.start)} → ${seconds(clip.start + clip.duration)}` }),
            el("span", { textContent: `${clip.duration.toFixed(2)} s · ${clip.image ? clip.image.split("/").pop() : "no image"}` }), clipPlay);
        promptBox.disabled = false;
        promptBox.placeholder = "Prompt for this shot, sent out of the prompts output: what we see, who does what, camera, light, mood.";
        if (inspected !== clip.id || document.activeElement !== promptBox) promptBox.value = clip.prompt || "";
        inspected = clip.id;
    }

    promptBox.addEventListener("input", () => {
        const clip = board.clips.find(c => c.id === inspected);
        if (!clip) return;
        clip.prompt = promptBox.value;
        if (clip.render === false) { clip.render = true; render(); }
        if (storyWidget) storyWidget.value = serializeBoard(board);
        node.setDirtyCanvas?.(true, true);
    });
    promptBox.addEventListener("change", () => {
        const clip = board.clips.find(c => c.id === inspected);
        if (clip) { clip.prompt = promptBox.value.trim(); commit(); }
    });
    for (const type of ["keydown", "keyup", "keypress", "wheel", "pointerdown", "copy", "paste", "cut"]) {
        promptBox.addEventListener(type, event => event.stopPropagation());
    }

    function commit() {
        if (storyWidget) storyWidget.value = serializeBoard(board);
        node.properties = { ...(node.properties || {}), apexStoryboardZoom: pps, apexStoryboardSnap: snapping };
        render();
        loadSound();
        node.setDirtyCanvas?.(true, true);
        app.graph?.setDirtyCanvas?.(true, true);
    }

    function timeAt(clientX) {
        const box = lanes.getBoundingClientRect();
        return Math.max(0, (clientX - box.left) / pps);
    }

    function trackAt(clientY) {
        const box = lanes.getBoundingClientRect();
        return Math.min(board.tracks, Math.max(1, Math.floor((clientY - box.top) / LANE) + 1));
    }

    function snap(time, ignore) {
        return snapping ? snapTime(time, board, { grid: 0.25, reach: SNAP_PX / pps, ignore }) : round(Math.max(0, time), 0.01);
    }

    function render() {
        const mode = modeWidget?.value || "all";
        const warn = overlapping(board);
        const order = new Map(orderedClips(board).map((clip, i) => [clip.id, i + 1]));
        const end = boardEnd(board);
        const song = span();
        const width = Math.max(60, end + 15, (song && Number.isFinite(song.end) ? song.end : 0) + 5) * pps;
        snapButton.classList.toggle("on", snapping);
        const selected = board.clips.filter(c => c.selected).length, green = board.clips.filter(isGreen).length;
        const toRender = mode === "all" ? board.clips.length : green;
        status.textContent = `${board.clips.length} clips · ${green} green · ${selected} selected · ends ${seconds(end)} · next queue renders ${toRender}${mode === "all" ? " (all)" : ""}`;

        heads.replaceChildren(...Array.from({ length: board.tracks }, (_, i) => {
            const track = i + 1, count = board.clips.filter(c => c.track === track).length;
            const head = el("div", { className: "apex-sb-head" }, [el("b", { textContent: `V${track}` }),
                el("span", { textContent: `${count} clip${count === 1 ? "" : "s"}` })]);
            if (track === board.tracks && track > 1 && !count) {
                head.append(el("span", { textContent: "remove track", style: "cursor:pointer;text-decoration:underline",
                    onclick: () => { board.tracks -= 1; commit(); } }));
            }
            return head;
        }), el("div", { className: "apex-sb-head audio" }, [el("b", { textContent: "♫ Audio" }),
            el("span", { textContent: soundLabel(), title: soundLabel() })]));

        const step = pps >= 60 ? 1 : pps >= 20 ? 5 : pps >= 8 ? 10 : 30;
        const ticks = [];
        for (let t = 0; t * pps <= width; t += step) {
            ticks.push(el("div", { className: "apex-sb-tick", textContent: seconds(t).replace(/\.0$/, ""), style: `left:${t * pps}px` }));
            if (step >= 5) for (let m = 1; m < step && (t + m) * pps <= width; m += step >= 10 ? 5 : 1) {
                ticks.push(el("div", { className: "apex-sb-tick minor", style: `left:${(t + m) * pps}px` }));
            }
        }
        ruler.style.width = `${width}px`;
        ruler.replaceChildren(...ticks);

        lanes.style.width = `${width}px`;
        lanes.replaceChildren(...Array.from({ length: board.tracks }, (_, i) => {
            const track = i + 1;
            const lane = el("div", { className: "apex-sb-lane" });
            lane.dataset.track = String(track);
            for (const clip of board.clips.filter(c => c.track === track)) lane.append(clipElement(clip, order.get(clip.id), warn.has(clip.id), mode));
            return lane;
        }));
        audioLane.style.width = `${width}px`;
        playheadLine.style.height = `${RULER + board.tracks * LANE + AUDIO}px`;
        renderInspector();
        showTime(currentTime());
    }

    // Playhead, preview monitor and transport
    function playEnd() {
        const song = span();
        return Math.max(boardEnd(board), song && Number.isFinite(song.end) ? song.end : 0);
    }

    function currentTime() {
        if (!playing) return playhead;
        const now = playing.audioClock ? audioCtx().currentTime : performance.now() / 1000;
        return Math.min(playing.stopAt, playing.from + Math.max(0, now - playing.began));
    }

    function showTime(t) {
        playheadLine.style.left = `${t * pps}px`;
        timeLabel.textContent = `${seconds(t)} / ${seconds(playEnd())}`;
        playButton.textContent = playing ? "❚❚ Pause" : "▶ Play";
        playButton.classList.toggle("on", !!playing);
        const clip = clipAt(board, t);
        const key = clip ? `${clip.id}|${clip.image}|${clip.prompt}` : null;
        if (key !== monitorKey) {
            monitorKey = key;
            if (clip?.image) { monitorImage.src = imageUrl(clip.image); monitorImage.style.display = "block"; }
            else { monitorImage.removeAttribute("src"); monitorImage.style.display = "none"; }
            monitorGap.textContent = clip ? "No image (prompt only)" : "No clip here";
            monitorGap.style.display = clip?.image ? "none" : "flex";
            const number = clip ? orderedClips(board).findIndex(c => c.id === clip.id) + 1 : 0;
            monitorCaption.textContent = clip ? `#${number} · V${clip.track} · ${clip.prompt || "no prompt"}` : "";
            monitorCaption.style.display = clip ? "block" : "none";
            monitorCaption.title = clip?.prompt || "";
        }
        monitorTime.textContent = seconds(t);
        drawAudio();
    }

    function savePlayhead() {
        node.properties = { ...(node.properties || {}), apexStoryboardPlayhead: round(playhead) };
    }

    function seek(t) {
        const wasPlaying = playing && !playing.clipId;
        stopPlay();
        playhead = Math.max(0, round(t, 0.01));
        savePlayhead();
        if (wasPlaying) play(playhead);
        else showTime(playhead);
    }

    function stopPlay() {
        if (!playing) return;
        playhead = currentTime();
        try { playing.source?.stop(); } catch {}
        playing = null;
        savePlayhead();
        render();
    }

    function play(from = playhead, stopAt = null, clipId = null) {
        stopPlay();
        const end = stopAt ?? playEnd();
        if (end <= 0) return;
        if (from >= end - 0.02) from = 0;
        let source = null;
        const song = span();
        if (sound.buffer && song) {
            const ctx = audioCtx();
            ctx.resume?.();
            const at = Math.max(from, song.offset), until = Math.min(end, song.end);
            if (until > at) {
                source = ctx.createBufferSource();
                source.buffer = sound.buffer;
                source.connect(ctx.destination);
                source.start(ctx.currentTime + (at - from), song.start + (at - song.offset), until - at);
            }
        }
        // Follow the audio clock only while it runs; a suspended context (no click yet) would freeze the playhead.
        const audioClock = !!source && audioCtx().state === "running";
        playing = { from, stopAt: end, clipId, source, audioClock, began: audioClock ? audioCtx().currentTime : performance.now() / 1000 };
        const mine = playing;
        const tick = () => {
            if (playing !== mine || destroyed) return;
            const t = currentTime();
            if (t >= mine.stopAt - 1e-3) {
                try { mine.source?.stop(); } catch {}
                playing = null;
                playhead = clipId ? from : 0;
                savePlayhead();
                render();
                return;
            }
            showTime(t);
            const x = t * pps, view = scroll.clientWidth;
            if (x < scroll.scrollLeft || x > scroll.scrollLeft + view - 40) scroll.scrollLeft = Math.max(0, x - 40);
            requestAnimationFrame(tick);
        };
        requestAnimationFrame(tick);
        render();
    }

    function togglePlay() {
        if (playing) stopPlay(); else play(playhead);
    }

    function scrub(event) {
        if (event.button !== 0) return;
        event.preventDefault(); event.stopPropagation();
        root.focus({ preventScroll: true });
        seek(timeAt(event.clientX));
        const move = e => seek(timeAt(e.clientX));
        window.addEventListener("pointermove", move);
        window.addEventListener("pointerup", () => window.removeEventListener("pointermove", move), { once: true });
    }

    function drawAudio() {
        const ratio = window.devicePixelRatio || 1, view = Math.max(1, scroll.clientWidth), left = scroll.scrollLeft;
        if (canvas.width !== Math.round(view * ratio) || canvas.height !== Math.round(AUDIO * ratio)) {
            canvas.width = Math.round(view * ratio); canvas.height = Math.round(AUDIO * ratio);
            canvas.style.width = `${view}px`; canvas.style.height = `${AUDIO - 1}px`;
        }
        const g = canvas.getContext("2d");
        g.setTransform(ratio, 0, 0, ratio, 0, 0);
        g.clearRect(0, 0, view, AUDIO);
        const windows = board.clips.filter(c => c.selected).map(c => [c.start, c.start + c.duration]);
        for (const [a, b] of windows) { g.fillStyle = "rgba(240,180,41,.16)"; g.fillRect(a * pps - left, 0, (b - a) * pps, AUDIO); }
        const song = span(), mid = (AUDIO - 1) / 2;
        g.font = "11px system-ui,sans-serif";
        if (!song) {
            g.fillStyle = "#5d6576";
            g.fillText("No song: click + Audio or drop an audio file here. Drag it to move, drag its edges to trim.", 8, mid + 4);
            return;
        }
        const x0 = song.offset * pps - left, x1 = Number.isFinite(song.length) ? x0 + song.length * pps : view;
        g.fillStyle = "#1b2533"; g.fillRect(x0, 2, x1 - x0, AUDIO - 5);
        g.strokeStyle = songSelected ? "#f0b429" : "#4a5263"; g.lineWidth = songSelected ? 2 : 1;
        g.strokeRect(x0 + 0.5, 2.5, x1 - x0 - 1, AUDIO - 6);
        const { peaks, perSecond } = sound;
        for (let x = Math.max(0, Math.floor(x0)); x < Math.min(view, x1) && peaks.length; x++) {
            const t = (left + x) / pps, fileT = song.start + (t - song.offset);
            const a = Math.floor(fileT * perSecond);
            if (a < 0) continue;
            if (a >= peaks.length) break;
            const b = Math.max(a + 1, Math.floor((fileT + 1 / pps) * perSecond));
            let peak = 0;
            for (let i = a; i < b && i < peaks.length; i++) peak = Math.max(peak, peaks[i]);
            g.fillStyle = windows.some(([s, e]) => t >= s && t < e) ? "#f0b429" : "#4f7fae";
            const h = Math.max(1, peak * (mid - 5));
            g.fillRect(x, mid - h, 1, h * 2);
        }
        g.fillStyle = "rgba(0,0,0,.62)";
        const name = board.audio.file.split("/").pop(), labelX = Math.max(x0, 0) + 4;
        g.fillRect(labelX - 2, 4, Math.min(260, g.measureText(name).width + 6), 14);
        g.fillStyle = "#e6e9f0"; g.fillText(name, labelX + 1, 15);
    }

    function span() {
        return songSpan(board.audio, sound.key === board.audio?.file ? sound.fileSeconds : 0);
    }

    function soundLabel() {
        if (!board.audio) return "No song";
        if (sound.key !== board.audio.file || !sound.buffer) return sound.label;
        const song = span();
        return `${board.audio.file.split("/").pop()} · from ${seconds(song.start)} · ${song.length.toFixed(1)} s at ${seconds(song.offset)}`;
    }

    async function addAudio(file) {
        status.textContent = `Uploading ${file.name}…`;
        try {
            const name = await uploadFile(file);
            if (destroyed) return;
            board.audio = { file: name, start: 0, duration: 0, offset: 0 };
            commit();
        } catch (exc) { status.textContent = `${file.name}: ${exc.message}`; }
    }

    function songHandle(clientX) {
        const song = span();
        if (!song) return null;
        const t = timeAt(clientX), x = (t - song.offset) * pps, w = song.length * pps;
        if (t < song.offset || t > song.end) return null;
        if (x <= 7) return "left";
        if (Number.isFinite(w) && w - x <= 7) return "right";
        return "move";
    }

    function onAudioDown(event) {
        if (event.button !== 0) return;
        const handle = songHandle(event.clientX);
        if (!handle) { if (songSelected) { songSelected = false; drawAudio(); } scrub(event); return; }
        event.preventDefault(); event.stopPropagation();
        root.focus({ preventScroll: true });
        songSelected = true;
        const base = { ...board.audio }, length = span().length, startX = event.clientX;
        let moved = false;
        const move = e => {
            if (!moved && Math.abs(e.clientX - startX) < 3) return;
            moved = true;
            const dt = (e.clientX - startX) / pps;
            if (handle === "move") {
                board.audio.offset = round(Math.max(0, snap(base.offset + dt, new Set())));
            } else if (handle === "left") {
                const limit = Number.isFinite(length) ? length - 0.25 : Infinity;
                const d = Math.min(limit, Math.max(-Math.min(base.start, base.offset), snap(base.offset + dt, new Set()) - base.offset));
                board.audio.offset = round(base.offset + d);
                board.audio.start = round(base.start + d);
                board.audio.duration = Number.isFinite(length) ? round(length - d) : 0;
            } else {
                const most = sound.fileSeconds ? sound.fileSeconds - base.start : Infinity;
                board.audio.duration = round(Math.min(most, Math.max(0.25, snap(base.offset + length + dt, new Set()) - base.offset)));
            }
            render();
        };
        window.addEventListener("pointermove", move);
        window.addEventListener("pointerup", () => {
            window.removeEventListener("pointermove", move);
            if (moved) commit(); else { seek(timeAt(startX)); drawAudio(); }
        }, { once: true });
    }

    async function loadSound() {
        const key = board.audio?.file || null;
        if (key === sound.key) return;
        sound = { key, peaks: [], perSecond: 40, buffer: null, fileSeconds: 0, label: key ? `Loading ${key.split("/").pop()}…` : "No song" };
        render();
        if (!key) return;
        try {
            const response = await api.fetchApi(`/view?${new URLSearchParams(imageUrlParts(key))}`);
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            const buffer = await audioCtx().decodeAudioData(await response.arrayBuffer());
            if (destroyed || sound.key !== key) return;
            const channels = Array.from({ length: buffer.numberOfChannels }, (_, i) => buffer.getChannelData(i));
            const data = computePeaks(channels, buffer.sampleRate);
            sound = { key, peaks: data.peaks, perSecond: data.perSecond, buffer, fileSeconds: buffer.duration, label: key.split("/").pop() };
        } catch (exc) {
            if (sound.key === key) sound = { ...sound, label: `Can't read audio (${exc.message})` };
        }
        render();
    }

    function clipElement(clip, number, warned, mode) {
        const item = el("div", { className: "apex-sb-clip", title: clip.prompt || clip.image || "Empty clip" });
        item.classList.toggle("sel", !!clip.selected);
        item.classList.toggle("warn", warned);
        item.classList.toggle(isGreen(clip) ? "todo" : "done", true);
        item.style.left = `${clip.start * pps}px`;
        item.style.width = `${Math.max(6, clip.duration * pps)}px`;
        if (clip.image) item.style.backgroundImage = `url("${imageUrl(clip.image)}")`;
        item.append(el("div", { className: "lbl", textContent: `#${number} · ${clip.duration.toFixed(2).replace(/0$/, "")}s${clip.prompt ? " · ✎" : ""}${warned ? " · overlap" : ""}` }),
            el("div", { className: "h l" }), el("div", { className: "h r" }),
            el("div", { className: "dot", title: isGreen(clip) ? "Green: renders next queue. Click to mark done (yellow)." : "Yellow: rendered. Click to mark green (render again)." }));
        item.lastChild.addEventListener("pointerdown", event => { event.stopPropagation(); event.preventDefault(); setRender([clip], !isGreen(clip)); });
        item.addEventListener("pointerdown", event => startDrag(event, clip));
        item.addEventListener("dblclick", event => { event.stopPropagation(); editPrompt(clip); });
        item.addEventListener("contextmenu", event => { event.preventDefault(); event.stopPropagation(); openMenu(event, clip); });
        return item;
    }

    function startDrag(event, clip) {
        if (event.button !== 0) return;
        event.stopPropagation();
        root.focus({ preventScroll: true });
        const toggle = event.ctrlKey || event.metaKey || event.shiftKey;
        if (toggle) clip.selected = !clip.selected;
        else if (!clip.selected) board.clips.forEach(c => { c.selected = c === clip; });
        const handle = event.target.classList?.contains("h") ? (event.target.classList.contains("l") ? "left" : "right") : "move";
        const group = handle === "move" ? board.clips.filter(c => c.selected) : [clip];
        drag = { clip, handle, x: event.clientX, track: clip.track, moved: false,
            origin: new Map(group.map(c => [c.id, { start: c.start, duration: c.duration, track: c.track }])) };
        render();
        window.addEventListener("pointermove", onDrag);
        window.addEventListener("pointerup", endDrag, { once: true });
    }

    function onDrag(event) {
        if (!drag) return;
        const dt = (event.clientX - drag.x) / pps;
        if (!drag.moved && Math.abs(event.clientX - drag.x) < 3 && trackAt(event.clientY) === drag.track) return;
        drag.moved = true;
        const ignore = new Set(drag.origin.keys());
        const base = drag.origin.get(drag.clip.id);
        if (drag.handle === "move") {
            const start = snap(base.start + dt, ignore);
            let shift = start - base.start;
            const minStart = Math.min(...[...drag.origin.values()].map(o => o.start));
            shift = Math.max(shift, -minStart);
            const trackShift = trackAt(event.clientY) - base.track;
            const origins = [...drag.origin.values()].map(o => o.track);
            const safeShift = Math.min(Math.max(trackShift, 1 - Math.min(...origins)), board.tracks - Math.max(...origins));
            for (const c of board.clips) {
                const o = drag.origin.get(c.id);
                if (o) { c.start = round(o.start + shift); c.track = o.track + safeShift; }
            }
        } else if (drag.handle === "right") {
            const endTime = snap(base.start + base.duration + dt, ignore);
            drag.clip.duration = clampDuration(endTime - base.start);
        } else {
            const end = base.start + base.duration;
            const start = Math.min(snap(base.start + dt, ignore), end - 0.25);
            const clamped = Math.max(start, end - MAX_SECONDS, 0);
            drag.clip.start = round(clamped);
            drag.clip.duration = clampDuration(end - clamped);
        }
        render();
    }

    function endDrag() {
        window.removeEventListener("pointermove", onDrag);
        // Moving or resizing changes the clip's length or its stretch of audio, so it needs a new render.
        if (drag?.moved) for (const id of drag.origin.keys()) { const c = board.clips.find(x => x.id === id); if (c) c.render = true; }
        drag = null;
        commit();
    }

    function isGreen(clip) { return clip.render !== false; }

    function look(clip) { return JSON.stringify([clip.image, clip.prompt, clip.start, clip.duration, clip.track]); }

    function setRender(clips, value) {
        clips.forEach(c => { c.render = value; });
        commit();
    }

    function deleteSelected() {
        const before = board.clips.length;
        board.clips = board.clips.filter(c => !c.selected);
        if (board.clips.length !== before) commit();
    }

    function editPrompt(clip) {
        board.clips.forEach(c => { c.selected = c === clip; });
        commit();
        promptBox.focus();
        promptBox.setSelectionRange(promptBox.value.length, promptBox.value.length);
    }

    async function addFiles(files, track, start) {
        // Copy the files first: a drop's file list (and a reset file input) empties after the first await.
        const list = [...(files || [])];
        const audioFile = list.find(isAudioFile);
        const images = list.filter(isImageFile);
        if (!audioFile && !images.length) {
            if (list.length) status.textContent = `Not an image or audio file: ${list.map(f => f.name).join(", ")}`;
            return;
        }
        if (audioFile) await addAudio(audioFile);
        let at = start, added = 0;
        try {
            for (const file of images) {
                status.textContent = `Uploading ${file.name}…`;
                const image = await uploadFile(file);
                if (destroyed) return;
                const clip = addClip(board, { track, start: at, image, duration: DEFAULT_SECONDS });
                at = clip.start + clip.duration;
                added += 1;
            }
        } catch (exc) {
            if (added) commit();
            status.textContent = `${exc.message}`;
            return;
        }
        if (images.length) commit();
    }

    function closeMenu() { menu?.remove(); menu = null; }

    function openMenu(event, clip) {
        closeMenu();
        if (!clip.selected) { board.clips.forEach(c => { c.selected = c === clip; }); render(); }
        const targets = board.clips.filter(c => c.selected);
        const item = (label, action) => el("div", { textContent: label, onclick: () => { closeMenu(); action(); } });
        menu = el("div", { className: "apex-sb-menu" }, [
            item("▶ Play from here", () => play(clip.start)),
            item("● Mark green (render next queue)", () => setRender(targets, true)),
            item("● Mark done (yellow)", () => setRender(targets, false)),
            el("hr"),
            item("Edit prompt…", () => editPrompt(clip)),
            item("Replace image…", () => {
                const picker = el("input", { type: "file", accept: "image/*" });
                picker.onchange = async () => {
                    const file = picker.files?.[0];
                    if (!file) return;
                    try { clip.image = await uploadFile(file); clip.render = true; commit(); } catch (exc) { status.textContent = exc.message; }
                };
                picker.click();
            }),
            item("Duplicate", () => {
                const copies = targets.map(c => ({ ...c, id: newId(), start: round(trackEnd(board, c.track)), selected: true, render: true }));
                targets.forEach(c => { c.selected = false; });
                board.clips.push(...copies);
                commit();
            }),
            el("hr"),
            item(targets.length > 1 ? `Delete ${targets.length} clips` : "Delete", () => deleteSelected()),
        ]);
        menu.style.left = `${event.clientX}px`;
        menu.style.top = `${event.clientY}px`;
        document.body.append(menu);
        setTimeout(() => window.addEventListener("pointerdown", outside, { once: true }), 0);
    }

    function outside(event) { if (menu && !menu.contains(event.target)) closeMenu(); else if (menu) window.addEventListener("pointerdown", outside, { once: true }); }

    fileInput.onchange = () => {
        const sel = board.clips.find(c => c.selected);
        const track = sel?.track || 1;
        addFiles(fileInput.files, track, trackEnd(board, track));
        fileInput.value = "";
    };
    lanes.addEventListener("pointerdown", event => {
        if (event.target.closest(".apex-sb-clip") || event.button !== 0) return;
        root.focus({ preventScroll: true });
        if (!(event.ctrlKey || event.metaKey) && board.clips.some(c => c.selected)) { board.clips.forEach(c => { c.selected = false; }); commit(); }
    });
    lanes.addEventListener("dragover", event => {
        if (![...(event.dataTransfer?.types || [])].includes("Files")) return;
        event.preventDefault(); event.stopPropagation();
        lanes.querySelectorAll(".drop").forEach(lane => lane.classList.remove("drop"));
        lanes.children[trackAt(event.clientY) - 1]?.classList.add("drop");
    });
    lanes.addEventListener("dragleave", () => lanes.querySelectorAll(".drop").forEach(lane => lane.classList.remove("drop")));
    lanes.addEventListener("drop", event => {
        if (!event.dataTransfer?.files?.length) return;
        event.preventDefault(); event.stopPropagation();
        lanes.querySelectorAll(".drop").forEach(lane => lane.classList.remove("drop"));
        addFiles(event.dataTransfer.files, trackAt(event.clientY), snap(timeAt(event.clientX), new Set()));
    });
    scroll.addEventListener("wheel", event => {
        if (!(event.ctrlKey || event.metaKey)) { event.stopPropagation(); return; }
        event.preventDefault(); event.stopPropagation();
        const anchor = timeAt(event.clientX), offset = event.clientX - scroll.getBoundingClientRect().left;
        pps = Math.min(400, Math.max(6, pps * (event.deltaY < 0 ? 1.15 : 1 / 1.15)));
        render();
        scroll.scrollLeft = anchor * pps - offset;
        node.properties = { ...(node.properties || {}), apexStoryboardZoom: pps };
    }, { passive: false });
    root.addEventListener("keydown", event => {
        if (event.target.matches?.("input,textarea")) return;
        const key = event.key.toLowerCase();
        if (key === "delete" || key === "backspace") { if (songSelected && !board.clips.some(c => c.selected)) { board.audio = null; songSelected = false; commit(); } else deleteSelected(); }
        else if (key === "a" && (event.ctrlKey || event.metaKey)) { board.clips.forEach(c => { c.selected = true; }); commit(); }
        else if (key === "s" && !event.ctrlKey && !event.metaKey) { snapping = !snapping; commit(); }
        else if (key === "r" && !event.ctrlKey && !event.metaKey) { const sel = board.clips.filter(c => c.selected); if (sel.length) setRender(sel, !sel.every(isGreen)); }
        else if (key === "escape") { stopPlay(); board.clips.forEach(c => { c.selected = false; }); commit(); }
        else if (key === " ") { togglePlay(); }
        else if (key === "home") { seek(0); }
        else if (key === "end") { seek(playEnd()); }
        else return;
        event.preventDefault(); event.stopPropagation();
    });
    root.addEventListener("dblclick", event => event.stopPropagation());
    snapButton.onclick = () => { snapping = !snapping; commit(); };
    playButton.onclick = () => togglePlay();
    ruler.addEventListener("pointerdown", scrub);
    audioLane.addEventListener("pointerdown", onAudioDown);
    audioLane.addEventListener("pointermove", event => {
        const handle = songHandle(event.clientX);
        audioLane.style.cursor = handle === "move" ? "grab" : handle ? "ew-resize" : "col-resize";
    });
    audioLane.addEventListener("dragover", event => {
        if (![...(event.dataTransfer?.types || [])].includes("Files")) return;
        event.preventDefault(); event.stopPropagation();
    });
    audioLane.addEventListener("drop", event => {
        const file = [...(event.dataTransfer?.files || [])].find(isAudioFile);
        if (!file) return;
        event.preventDefault(); event.stopPropagation();
        addAudio(file);
    });
    audioLane.addEventListener("contextmenu", event => {
        event.preventDefault(); event.stopPropagation();
        closeMenu();
        const item = (label, action) => el("div", { textContent: label, onclick: () => { closeMenu(); action(); } });
        menu = el("div", { className: "apex-sb-menu" }, board.audio ? [
            item("Replace audio…", () => audioInput.click()),
            item("Reset trim and position", () => { board.audio = { ...board.audio, start: 0, duration: 0, offset: 0 }; commit(); }),
            el("hr"),
            item("Remove audio", () => { board.audio = null; songSelected = false; commit(); }),
        ] : [item("Import audio…", () => audioInput.click())]);
        menu.style.left = `${event.clientX}px`;
        menu.style.top = `${event.clientY}px`;
        document.body.append(menu);
        setTimeout(() => window.addEventListener("pointerdown", outside, { once: true }), 0);
    });
    audioInput.onchange = () => { const file = audioInput.files?.[0]; if (file) addAudio(file); audioInput.value = ""; };
    scroll.addEventListener("scroll", () => drawAudio());

    render();
    loadSound();
    return {
        element: root,
        reload() { board = parseBoard(storyWidget?.value); render(); loadSound(); },
        // The storyboard ran (or was reused from cache) in queue `promptId`: remember which clips went in, and how
        // they looked, so only unchanged ones turn yellow when that queue finishes.
        rendering(promptId, ids) {
            const wanted = ids ?? board.clips.filter(c => (modeWidget?.value === "all") || isGreen(c)).map(c => c.id);
            pendingRender = { promptId, looks: new Map(board.clips.filter(c => wanted.includes(c.id)).map(c => [c.id, look(c)])) };
        },
        queueFinished(promptId, ok) {
            if (!pendingRender || (promptId && pendingRender.promptId !== promptId)) return;
            const { looks } = pendingRender;
            pendingRender = null;
            if (!ok) return;
            const done = board.clips.filter(c => looks.get(c.id) === look(c) && isGreen(c));
            if (done.length) setRender(done, false);
        },
        render,
        destroy() { destroyed = true; stopPlay(); closeMenu(); window.removeEventListener("pointermove", onDrag); },
    };
}

function storyboardNodes() {
    return (app.graph?.nodes || []).filter(node => node.type === "ApexStoryboardEditor" && node._apexStoryboard);
}

function listenToQueue() {
    const byId = id => storyboardNodes().find(node => String(node.id) === String(id).split(":").pop() || String(node.id) === String(id));
    api.addEventListener("executed", ({ detail }) => {
        const ids = detail?.output?.apex_storyboard_rendering;
        if (Array.isArray(ids)) byId(detail.display_node ?? detail.node)?._apexStoryboard.rendering(detail.prompt_id, ids);
    });
    api.addEventListener("execution_cached", ({ detail }) => {
        for (const id of detail?.nodes || []) byId(id)?._apexStoryboard.rendering(detail.prompt_id, null);
    });
    api.addEventListener("execution_success", ({ detail }) => storyboardNodes().forEach(node => node._apexStoryboard.queueFinished(detail?.prompt_id, true)));
    for (const type of ["execution_error", "execution_interrupted"]) {
        api.addEventListener(type, ({ detail }) => storyboardNodes().forEach(node => node._apexStoryboard.queueFinished(detail?.prompt_id, false)));
    }
}

app.registerExtension({
    name: "ApexArtist.StoryboardEditor",
    async setup() {
        listenToQueue();
        if (!document.getElementById("apex-storyboard-style")) {
            document.head.append(el("style", { id: "apex-storyboard-style", textContent: STYLE }));
        }
    },
    async beforeRegisterNodeDef(nodeType, nodeData) {
        if (nodeData.name !== "ApexStoryboardEditor") return;
        const created = nodeType.prototype.onNodeCreated;
        nodeType.prototype.onNodeCreated = function () {
            const result = created?.apply(this, arguments);
            const storyWidget = this.widgets?.find(widget => widget.name === "storyboard");
            if (storyWidget && !String(storyWidget.value || "").trim()) storyWidget.value = serializeBoard(emptyBoard());
            hideWidget(storyWidget);
            this._apexStoryboard = makeEditor(this);
            this.addDOMWidget("storyboard_editor", "ApexStoryboardEditorWidget", this._apexStoryboard.element, {
                serialize: false, hideOnZoom: false, getMinHeight: () => 450,
            });
            const modeWidget = this.widgets?.find(widget => widget.name === "mode");
            if (modeWidget) {
                const changed = modeWidget.callback;
                const node = this;
                modeWidget.callback = function () { const r = changed?.apply(this, arguments); node._apexStoryboard?.render(); return r; };
            }
            this.setSize([Math.max(this.size[0], 960), Math.max(this.size[1], 590)]);
            return result;
        };
        const configured = nodeType.prototype.onConfigure;
        nodeType.prototype.onConfigure = function () {
            const result = configured?.apply(this, arguments);
            hideWidget(this.widgets?.find(widget => widget.name === "storyboard"));
            this._apexStoryboard?.reload();
            return result;
        };
        const removed = nodeType.prototype.onRemoved;
        nodeType.prototype.onRemoved = function () {
            this._apexStoryboard?.destroy();
            return removed?.apply(this, arguments);
        };
    },
});
