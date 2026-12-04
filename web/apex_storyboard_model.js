// Pure storyboard model helpers (no DOM), shared by the editor and its tests.
export const DEFAULT_SECONDS = 3;
export const MAX_SECONDS = 15;
export const MIN_SECONDS = 0.25;
export const MAX_TRACKS = 16;

export function emptyBoard() {
    return { version: 1, tracks: 3, clips: [] };
}

export function parseBoard(text) {
    let board;
    try { board = JSON.parse(text || "{}"); } catch { board = null; }
    if (!board || typeof board !== "object" || !Array.isArray(board.clips)) return emptyBoard();
    const clips = board.clips.filter(clip => clip && typeof clip === "object").map(clip => ({ ...clip }));
    const tracks = Math.min(MAX_TRACKS, Math.max(1, Number(board.tracks) || 3, ...clips.map(clip => Number(clip.track) || 1)));
    return { version: 1, tracks, clips };
}

export function serializeBoard(board) {
    return JSON.stringify({ version: 1, tracks: board.tracks, clips: board.clips });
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
        image, prompt: "", selected: false };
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

function linkById(graph, id) {
    if (!graph || id == null) return null;
    const viaGetter = typeof graph.getLink === "function" ? graph.getLink(id) : null;
    if (viaGetter) return viaGetter;
    return graph.links instanceof Map ? graph.links.get(id) ?? null : graph.links?.[id] ?? null;
}

function widgetValue(node, name) {
    return node?.widgets?.find(widget => widget.name === name)?.value;
}

// Find the audio file feeding the editor's `audio` input (through reroutes) so the sound lane can show it before a run.
// Returns {filename, start, duration} (duration 0 = to the end) or null when the audio is computed upstream.
export function audioSource(graph, node, maxHops = 16) {
    let linkId = node?.inputs?.find(input => input.name === "audio")?.link;
    for (let hop = 0; linkId != null && hop < maxHops; hop++) {
        const link = linkById(graph, linkId);
        const origin = link && graph.getNodeById?.(link.origin_id);
        if (!origin) return null;
        if (origin.type === "Reroute") { linkId = origin.inputs?.[0]?.link; continue; }
        if (origin.type === "LoadAudio") {
            const filename = widgetValue(origin, "audio");
            return typeof filename === "string" && filename ? { filename, start: 0, duration: 0 } : null;
        }
        if (origin.type === "ApexAudio") {
            if (origin.inputs?.find(input => input.name === "audio")?.link != null) return null;
            const filename = widgetValue(origin, "audio_file");
            if (typeof filename !== "string" || !filename || filename.startsWith("(none")) return null;
            return { filename, start: Math.max(0, Number(widgetValue(origin, "start_seconds")) || 0),
                duration: Math.max(0, Number(widgetValue(origin, "duration_seconds")) || 0) };
        }
        return null;
    }
    return null;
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
