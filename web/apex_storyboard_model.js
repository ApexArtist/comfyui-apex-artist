// Pure storyboard model helpers (no DOM), shared by the editor and its tests.
export const DEFAULT_SECONDS = 3;
export const DEFAULT_LIMIT = 15;
export const MIN_SECONDS = 0.25;
export const MAX_TRACKS = 16;

export function emptyBoard() {
    return { version: 1, tracks: 3, clips: [], audio: null, layout: parseLayout(null) };
}

export function parseBoard(text) {
    let board;
    try { board = JSON.parse(text || "{}"); } catch { board = null; }
    if (!board || typeof board !== "object" || !Array.isArray(board.clips)) return emptyBoard();
    const clips = board.clips.filter(clip => clip && typeof clip === "object").map(clip => ({ ...clip }));
    const tracks = Math.min(MAX_TRACKS, Math.max(1, Number(board.tracks) || 3, ...clips.map(clip => Number(clip.track) || 1)));
    return { version: 1, tracks, clips, audio: parseAudio(board.audio), rendered: parseRendered(board.rendered),
        layout: parseLayout(board.layout) };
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
    if (board.layout && JSON.stringify(parseLayout(board.layout)) !== JSON.stringify(parseLayout(null))) data.layout = board.layout;
    return JSON.stringify(data);
}

// What a clip renders from: if any of this changes, the clip needs rendering again.
export function clipLook(clip) {
    return JSON.stringify([clip.image, clip.prompt, clip.start, clip.duration, clip.track]);
}

const ENDS = ["execution_success", "execution_interrupted", "execution_error"];
function finishedAt(entry) {
    const done = (entry?.status?.messages || []).find(message => ENDS.includes(message?.[0]));
    return Number(done?.[1]?.timestamp) || 0;
}

// Which clips of `board` a Timeline saved, from its reports [{ track, start }] (track = 0-based timeline lane) for a
// queue that used board `used`. A report matches the queued clip that starts at that time (the lane only breaks a
// tie), and counts only while the clip still looks the same as when it was queued.
export function placedClipIds(board, used, placements) {
    const queued = new Map(used.clips.map(clip => [clip.id, clip]));
    const ids = new Set();
    for (const place of placements || []) {
        const start = Number(place?.start);
        if (!Number.isFinite(start)) continue;
        const at = used.clips.filter(clip => Math.abs((Number(clip.start) || 0) - start) < 0.002);
        const pick = at.length === 1 ? at[0] : at.find(clip => Number(clip.track) === Number(place.track) + 1);
        if (pick) ids.add(pick.id);
    }
    return board.clips.filter(clip => ids.has(clip.id) && queued.has(clip.id)
        && clipLook(queued.get(clip.id)) === clipLook(clip)).map(clip => clip.id);
}

// Read ComfyUI's /history (shared by every browser tab) for queues that ran storyboard node `nodeId` after
// board.rendered. A clip counts as rendered when one of those queues included it (a stopped or failed queue: only
// the clips a Timeline saved) and it still looks the same as in the board that queue used.
// Returns { ids, rendered } or null when there is nothing new.
export function renderedFromHistory(board, history, nodeId) {
    const since = board.rendered?.at || 0;
    const runs = [];
    for (const [promptId, entry] of Object.entries(history || {})) {
        const finished = entry?.status?.status_str === "success";
        const at = finishedAt(entry);
        if (!(at > since)) continue;
        const inputs = entry.prompt?.[2] || {};
        // A stopped or failed queue still counts the clips a Timeline saved before it ended.
        const placements = finished ? null : Object.values(entry.outputs || {}).flatMap(output =>
            Array.isArray(output?.apex_timeline_placed) ? output.apex_timeline_placed : []);
        if (placements && !placements.length) continue;
        for (const [key, output] of Object.entries(entry.outputs || {})) {
            let ids = output?.apex_storyboard_rendering;
            if (!Array.isArray(ids) || String(key).split(":").pop() !== String(nodeId)) continue;
            const text = inputs[key]?.inputs?.storyboard;
            if (typeof text !== "string") continue;
            const used = parseBoard(text);
            if (placements) {
                const saved = new Set(placedClipIds(used, used, placements));
                ids = ids.filter(id => saved.has(id));
            }
            if (ids.length) runs.push({ promptId, at, ids, used });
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

export function clampDuration(seconds, limit = DEFAULT_LIMIT) {
    return Math.min(limit, Math.max(MIN_SECONDS, round(seconds)));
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
    const clip = { id: newId(), track, start: round(start ?? trackEnd(board, track)), duration: clampDuration(duration, board.layout?.limit),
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

// ---- Layout: clip lengths, music-video templates and cuts on the beat ----

// template: null (none), "custom" (edited by hand after a template) or a TEMPLATES key. Lengths in seconds.
export const LAYOUT_DEFAULTS = { template: null, min: 2, max: 4, random: false, seed: 1, beat: true, bpm: 0, phase: 0 };

export function parseLayout(layout) {
    const src = layout && typeof layout === "object" ? layout : {};
    const num = (value, fallback) => (Number.isFinite(Number(value)) ? Number(value) : fallback);
    const limit = Math.min(86400, Math.max(MIN_SECONDS, num(src.limit, DEFAULT_LIMIT)));
    const min = Math.min(limit, Math.max(MIN_SECONDS, num(src.min, LAYOUT_DEFAULTS.min)));
    const max = Math.min(limit, Math.max(min, num(src.max, LAYOUT_DEFAULTS.max)));
    const template = src.template === "custom" || Object.hasOwn(TEMPLATES, src.template) ? src.template : null;
    const bpm = num(src.bpm, 0);
    return { template, min, max, limit, random: src.random === true, seed: Math.trunc(num(src.seed, 1)) || 1,
        beat: src.beat !== false, bpm: bpm >= 30 && bpm <= 300 ? bpm : 0, phase: Math.max(0, num(src.phase, 0)) };
}

// Each slot: track role (1 = singer on V1, 2/3 = scene tracks) and size (long, mid or short within min..max).
export const TEMPLATES = {
    performance: { label: "Performance", slots: [[1, "long"], [1, "mid"], [2, "short"], [1, "long"], [3, "short"]] },
    story: { label: "Story", slots: [[2, "long"], [3, "mid"], [1, "mid"], [2, "mid"], [3, "long"], [1, "short"]] },
    alternating: { label: "Alternating", slots: [[1, "mid"], [2, "mid"], [1, "mid"], [3, "mid"]] },
    fast: { label: "Fast cuts", slots: [[1, "short"], [2, "short"], [3, "short"], [2, "short"], [1, "short"], [3, "short"]] },
};

// Small seeded random generator (mulberry32): the same seed always gives the same lengths.
export function seededRandom(seed) {
    let a = (Number(seed) >>> 0) || 1;
    return () => {
        a = (a + 0x6d2b79f5) >>> 0;
        let t = a;
        t = Math.imul(t ^ (t >>> 15), t | 1);
        t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
}

// A slot length: fixed sizes without random, otherwise a seeded pick in the size's part of the range.
export function slotLength(layout, size, rand) {
    const { min, max } = layout, mid = (min + max) / 2;
    const [low, high] = size === "long" ? [mid, max] : size === "short" ? [min, mid] : [min, max];
    if (!layout.random) return size === "long" ? max : size === "short" ? min : mid;
    return low + (high - low) * rand();
}

// Length for the n-th clip added by hand or from the images input.
export function nthLength(layout, n) {
    const rand = seededRandom((layout.seed || 1) * 7919 + n);
    return slotLength(layout, "mid", rand);
}

// Beat times on the board for the song: the beat grid of the file (bpm, phase = first beat in the file) moved to
// where the song clip sits. Returns a function giving the nearest beat time, or null without a tempo.
export function beatGrid(layout, audio) {
    if (!layout.beat || !(layout.bpm > 0)) return null;
    const period = 60 / layout.bpm;
    const origin = (audio?.offset || 0) + ((layout.phase || 0) - (audio?.start || 0));
    return { period, nearest: time => origin + Math.round((time - origin) / period) * period };
}

function frameRound(seconds, fps) {
    return Math.round(seconds * fps) / fps;
}

// Lay the board out with a template. Clips keep their order inside their role (V1 = singer, V2+ = scenes), so
// pictures and prompts carry over; clips with a picture or prompt are never removed. Empty clips made by an earlier
// layout are made again. Cuts follow min/max/random, land on the beat when on, and snap to frames.
// songEnd: board time where the song ends (0 = unknown). Returns a new clip list; changed clips turn green.
export function arrangeBoard(board, layout, { fps = 24, songEnd = 0 } = {}) {
    const limit = layout.limit ?? DEFAULT_LIMIT;
    const template = TEMPLATES[layout.template];
    if (!template) return board.clips.map(clip => ({ ...clip }));
    const start = board.audio?.offset || 0;
    const target = songEnd > start ? songEnd : Math.max(boardEnd(board), start + 30);
    const kept = orderedClips(board).filter(clip => !(clip.auto && !clip.image && !(clip.prompt || "").trim()));
    const queues = { 1: kept.filter(clip => clip.track === 1), 2: kept.filter(clip => clip.track !== 1) };
    const rand = seededRandom(layout.seed);
    const grid = beatGrid(layout, board.audio);
    const out = [];
    let time = start, i = 0, guard = 0;
    while ((time < target - 1e-3 || queues[1].length || queues[2].length) && guard++ < 10000) {
        const [track, size] = template.slots[i % template.slots.length];
        i += 1;
        const role = track === 1 ? 1 : 2;
        const length = slotLength(layout, size, rand);
        if (time >= target - 1e-3 && !queues[role].length) continue;  // past the song: only place clips that remain
        let end = time + length;
        if (grid) {
            const beat = grid.nearest(end);
            const shortest = Math.max(MIN_SECONDS, Math.min(layout.min, grid.period));
            end = beat - time >= shortest - 1e-6 ? beat : beat + grid.period;
            if (end - time > limit + 1e-6) {
                end = end - grid.period >= time + MIN_SECONDS ? end - grid.period : time + limit;
            }
        }
        // The last cut ends with the song, and absorbs a leftover too short to be a clip of its own.
        if (time < target - 1e-3 && (end > target || target - end < layout.min) && target - time <= limit
            && target - time >= MIN_SECONDS) end = target;
        const duration = clampDuration(frameRound(end - time, fps), limit);
        const source = queues[role].shift();
        const clip = source ? { ...source } : { id: newId(), image: "", prompt: "", selected: false, render: true, auto: true };
        const placed = { track: source && source.track !== 1 && role === 2 ? source.track : track, start: round(frameRound(time, fps)), duration };
        if (source && (source.track !== placed.track || Math.abs(source.start - placed.start) > 1e-6 || Math.abs(source.duration - duration) > 1e-6)) {
            clip.render = true;
        }
        out.push(Object.assign(clip, placed));
        time = placed.start + duration;
    }
    return out;
}

// Rendered (yellow) clips that a new layout would move or resize.
export function movedRenderedCount(before, after) {
    const was = new Map(before.map(clip => [clip.id, clip]));
    return after.filter(clip => {
        const old = was.get(clip.id);
        return old && old.render === false && clip.render !== false;
    }).length;
}

// Tempo of decoded audio: { bpm, phase } (phase = time of the first beat in seconds), or null when unclear.
// Onset strength from 10 ms energy rises, autocorrelation over 60-200 BPM leaning toward 120, then the best phase.
export function detectTempo(channels, rate, { seconds = 120 } = {}) {
    const total = Math.min(channels[0]?.length || 0, Math.round(seconds * rate));
    const hop = Math.max(1, Math.round(rate / 100)), frames = Math.floor(total / hop);
    if (frames < 400) return null;
    const energy = new Float32Array(frames);
    for (let f = 0; f < frames; f++) {
        let sum = 0;
        for (const data of channels) for (let j = f * hop, end = j + hop; j < end; j++) sum += data[j] * data[j];
        energy[f] = Math.log1p(sum * 1000 / (hop * channels.length));
    }
    const onset = new Float32Array(frames);
    for (let f = 1; f < frames; f++) onset[f] = Math.max(0, energy[f] - energy[f - 1]);
    let best = null;
    for (let lag = Math.round(6000 / 200); lag <= Math.round(6000 / 60); lag++) {
        let score = 0;
        for (let f = 0; f + lag < frames; f++) score += onset[f] * onset[f + lag];
        score /= frames - lag;
        const bpm = 6000 / lag, lean = Math.exp(-0.5 * (Math.log2(bpm / 120) / 0.9) ** 2);
        if (!best || score * lean > best.value) best = { lag, value: score * lean, raw: score };
    }
    if (!best || !(best.raw > 0)) return null;
    // Refine: the period and phase whose beat comb collects the most onset over the whole stretch (within ±4%).
    const comb = (period, phase) => {
        let sum = 0;
        for (let k = 0, at = phase; at < frames - 1; k++, at = phase + k * period) {
            const i = Math.floor(at), f = at - i;
            sum += onset[i] * (1 - f) + onset[i + 1] * f;
        }
        return sum;
    };
    let period = best.lag, phase = 0, top = -1;
    for (let candidate = best.lag * 0.96; candidate <= best.lag * 1.04; candidate += best.lag * 0.001) {
        for (let p = 0; p < candidate; p += 0.5) {
            const score = comb(candidate, p) / Math.max(1, (frames - p) / candidate);
            if (score > top) { top = score; period = candidate; phase = p; }
        }
    }
    return { bpm: Math.round(6000 / period * 10) / 10, phase: round(phase * hop / rate, 0.01) };
}

// Put pictures from a track's image socket on that track. fill: the track's empty clips first (in time order), then
// new clips at the end of the track; pictures already on the board are ignored. replace: the track's clips whose
// picture came from its socket get the new pictures first. length(n) gives the n-th new clip's length.
// Returns { added, filled, replaced, skipped }.
export function applyIncomingImages(board, names, mode = "fill", length = () => DEFAULT_SECONDS, track = 1) {
    const result = { added: 0, filled: 0, replaced: 0, skipped: 0 };
    const onBoard = new Set(board.clips.map(clip => clip.image).filter(Boolean));
    const mine = () => orderedClips(board).filter(clip => clip.track === track);
    let queue = [...new Set((names || []).filter(name => typeof name === "string" && name))];
    if (mode === "replace") {
        for (const clip of mine().filter(c => c.fromInput && c.image)) {
            const name = queue.shift();
            if (!name) break;
            if (clip.image !== name) { clip.image = name; clip.render = true; result.replaced += 1; }
        }
    } else {
        const before = queue.length;
        queue = queue.filter(name => !onBoard.has(name));
        result.skipped = before - queue.length;
    }
    for (const clip of mine().filter(c => !c.image)) {
        const name = queue.shift();
        if (!name) break;
        clip.image = name; clip.fromInput = true; clip.render = true; delete clip.auto; result.filled += 1;
    }
    queue.forEach((name, n) => {
        const clip = addClip(board, { track, image: name, duration: length(n), start: trackEnd(board, track) });
        clip.fromInput = true;
        result.added += 1;
    });
    return result;
}
