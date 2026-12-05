// Pure storyboard model helpers (no DOM), shared by the editor and its tests.
export const DEFAULT_SECONDS = 3;
export const MAX_SECONDS = 15;
export const MIN_SECONDS = 0.25;
export const MAX_TRACKS = 16;

export function emptyBoard() {
    return { version: 1, tracks: 3, clips: [], audio: null };
}

export function parseBoard(text) {
    let board;
    try { board = JSON.parse(text || "{}"); } catch { board = null; }
    if (!board || typeof board !== "object" || !Array.isArray(board.clips)) return emptyBoard();
    const clips = board.clips.filter(clip => clip && typeof clip === "object").map(clip => ({ ...clip }));
    const tracks = Math.min(MAX_TRACKS, Math.max(1, Number(board.tracks) || 3, ...clips.map(clip => Number(clip.track) || 1)));
    return { version: 1, tracks, clips, audio: parseAudio(board.audio), rendered: parseRendered(board.rendered) };
}

// The last finished queue whose results the board has taken in: { prompt_id, at } (at = server time in ms).
export function parseRendered(rendered) {
    if (!rendered || typeof rendered !== "object" || !(Number(rendered.at) > 0)) return null;
    return { prompt_id: String(rendered.prompt_id || ""), at: Number(rendered.at) };
}

// The board's song clip: file in the input folder, start = seconds into the file, duration = seconds used
// (0 = to the end of the file), offset = board time where it begins.
export function parseAudio(audio) {
    if (!audio || typeof audio !== "object" || typeof audio.file !== "string" || !audio.file) return null;
    const num = value => Math.max(0, Number(value) || 0);
    return { file: audio.file, start: num(audio.start), duration: num(audio.duration), offset: num(audio.offset) };
}

export function serializeBoard(board) {
    const data = { version: 1, tracks: board.tracks, clips: board.clips };
    if (board.audio) data.audio = board.audio;
    if (board.rendered) data.rendered = board.rendered;
    return JSON.stringify(data);
}

// What a clip renders from: if any of this changes, the clip needs rendering again.
export function clipLook(clip) {
    return JSON.stringify([clip.image, clip.prompt, clip.start, clip.duration, clip.track]);
}

function finishedAt(entry) {
    const done = (entry?.status?.messages || []).find(message => message?.[0] === "execution_success");
    return Number(done?.[1]?.timestamp) || 0;
}

// Read ComfyUI's /history (shared by every browser tab) for successful queues that ran storyboard node `nodeId`
// after board.rendered. A clip counts as rendered when one of those queues included it and it still looks the
// same as in the board that queue used. Returns { ids, rendered } or null when there is nothing new.
export function renderedFromHistory(board, history, nodeId) {
    const since = board.rendered?.at || 0;
    const runs = [];
    for (const [promptId, entry] of Object.entries(history || {})) {
        if (entry?.status?.status_str !== "success") continue;
        const at = finishedAt(entry);
        if (!(at > since)) continue;
        const inputs = entry.prompt?.[2] || {};
        for (const [key, output] of Object.entries(entry.outputs || {})) {
            const ids = output?.apex_storyboard_rendering;
            if (!Array.isArray(ids) || String(key).split(":").pop() !== String(nodeId)) continue;
            const used = inputs[key]?.inputs?.storyboard;
            if (typeof used === "string") runs.push({ promptId, at, ids, used: parseBoard(used) });
        }
    }
    if (!runs.length) return null;
    runs.sort((a, b) => a.at - b.at);
    const done = new Set();
    let last = null;
    for (const run of runs) {
        const was = new Map(run.used.clips.map(clip => [clip.id, clipLook(clip)]));
        for (const clip of board.clips) {
            if (run.ids.includes(clip.id) && was.get(clip.id) === clipLook(clip)) { done.add(clip.id); last = run; }
        }
    }
    // Runs of another board (a workflow whose editor has the same node id) match no clip: leave this board
    // untouched so opening a workflow doesn't mark it as edited.
    if (!last) return null;
    return { ids: [...done], rendered: { prompt_id: last.promptId, at: last.at } };
}

// Where the song clip sits on the board, given the decoded file length (0 if unknown).
export function songSpan(audio, fileSeconds = 0) {
    if (!audio) return null;
    const available = fileSeconds > 0 ? Math.max(0, fileSeconds - audio.start) : Infinity;
    const length = audio.duration > 0 ? Math.min(audio.duration, available) : available;
    return { offset: audio.offset, start: audio.start, length, end: audio.offset + length };
}

let counter = 0;
export function newId() {
    counter += 1;
    return `c${Date.now().toString(36)}${counter.toString(36)}`;
}

export function round(value, step = 0.001) {
    return Math.round(value / step) * step;
}

export function clampDuration(seconds) {
    return Math.min(MAX_SECONDS, Math.max(MIN_SECONDS, round(seconds)));
}

// Snap a time to the nearest clip edge on any track within `reach` seconds; otherwise to the grid.
export function snapTime(time, board, { grid = 0.25, reach = 0, ignore = new Set() } = {}) {
    let best = null, distance = Infinity;
    if (reach > 0) {
        for (const clip of board.clips) {
            if (ignore.has(clip.id)) continue;
            for (const edge of [clip.start, clip.start + clip.duration]) {
                const gap = Math.abs(edge - time);
                if (gap <= reach && gap < distance) { best = edge; distance = gap; }
            }
        }
    }
    return round(Math.max(0, best ?? Math.round(time / grid) * grid));
}

export function trackEnd(board, track, ignore = new Set()) {
    return board.clips.filter(clip => clip.track === track && !ignore.has(clip.id))
        .reduce((end, clip) => Math.max(end, clip.start + clip.duration), 0);
}

export function addClip(board, { track = 1, start = null, image = "", duration = DEFAULT_SECONDS } = {}) {
    const clip = { id: newId(), track, start: round(start ?? trackEnd(board, track)), duration: clampDuration(duration),
        image, prompt: "", selected: false, render: true };
    board.clips.push(clip);
    board.tracks = Math.max(board.tracks, track);
    return clip;
}

export function overlapping(board) {
    const ids = new Set();
    for (const a of board.clips) for (const b of board.clips) {
        if (a !== b && a.track === b.track && a.start < b.start + b.duration - 1e-6 && b.start < a.start + a.duration - 1e-6) {
            ids.add(a.id); ids.add(b.id);
        }
    }
    return ids;
}

export function boardEnd(board) {
    return board.clips.reduce((end, clip) => Math.max(end, clip.start + clip.duration), 0);
}

// Timeline order used by the backend: start, then track, then id.
export function orderedClips(board) {
    return [...board.clips].sort((a, b) => a.start - b.start || a.track - b.track || String(a.id).localeCompare(String(b.id)));
}

export function imageUrlParts(name) {
    const parts = String(name || "").split("/");
    const filename = parts.pop();
    return { filename, subfolder: parts.join("/"), type: "input" };
}

// The clip seen at `time`: the highest track wins where clips stack (upper tracks cover lower ones).
export function clipAt(board, time) {
    let best = null;
    for (const clip of board.clips) {
        if (time >= clip.start - 1e-6 && time < clip.start + clip.duration - 1e-6 && (!best || clip.track > best.track)) best = clip;
    }
    return best;
}

// Peak level per bucket (0-1) over [start, start + duration) of decoded channel data.
export function computePeaks(channels, rate, { start = 0, duration = 0, perSecond = 40 } = {}) {
    const total = channels[0]?.length || 0;
    const from = Math.min(total, Math.max(0, Math.round(start * rate)));
    const to = duration > 0 ? Math.min(total, from + Math.round(duration * rate)) : total;
    const seconds = (to - from) / rate;
    const points = Math.max(0, Math.min(20000, Math.round(seconds * perSecond)));
    if (!points) return { duration: Math.max(0, seconds), perSecond, peaks: [] };
    const size = (to - from) / points, peaks = new Array(points).fill(0);
    for (let i = 0; i < points; i++) {
        const a = from + Math.floor(i * size), b = Math.max(a + 1, from + Math.floor((i + 1) * size));
        let peak = 0;
        for (const data of channels) for (let j = a; j < b && j < to; j++) { const v = Math.abs(data[j]); if (v > peak) peak = v; }
        peaks[i] = peak;
    }
    const top = Math.max(...peaks) || 1;
    return { duration: seconds, perSecond: points / seconds, peaks: peaks.map(v => Math.round(v / top * 1000) / 1000) };
}
