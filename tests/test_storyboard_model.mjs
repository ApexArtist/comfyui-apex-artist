import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const source = await readFile(new URL("../web/apex_storyboard_model.js", import.meta.url), "utf8");
const m = await import(`data:text/javascript;base64,${Buffer.from(source).toString("base64")}`);

test("parses bad data as an empty three-track board", () => {
    assert.deepEqual(m.parseBoard("{oops"), m.emptyBoard());
    assert.deepEqual(m.parseBoard(""), m.emptyBoard());
    const board = m.parseBoard(JSON.stringify({ tracks: 1, clips: [{ id: "a", track: 5 }, null] }));
    assert.equal(board.tracks, 5);
    assert.equal(board.clips.length, 1);
});

test("adds 3-second clips after the track end, with no model-specific role", () => {
    const board = m.emptyBoard();
    const a = m.addClip(board, { track: 1, image: "storyboard/a.png" });
    const b = m.addClip(board, { track: 1 });
    const c = m.addClip(board, { track: 4, start: 1 });
    assert.equal(a.duration, m.DEFAULT_SECONDS);
    assert.equal(b.start, 3);
    assert.equal("role" in a, false);
    assert.equal(a.render, true, "new clips start green (to render)");
    assert.equal(board.tracks, 4);
    assert.equal(m.boardEnd(board), 6);
    assert.deepEqual(m.orderedClips(board).map(x => x.id), [a.id, c.id, b.id]);
});

test("clamps lengths and snaps to grid or nearby edges", () => {
    assert.equal(m.clampDuration(40), 15);
    assert.equal(m.clampDuration(0), 0.25);
    const board = { tracks: 2, clips: [{ id: "a", track: 1, start: 0, duration: 3.1 }] };
    assert.equal(m.snapTime(3.2, board), 3.25);
    assert.equal(m.snapTime(3.2, board, { reach: 0.2 }), 3.1);
    assert.equal(m.snapTime(3.2, board, { reach: 0.2, ignore: new Set(["a"]) }), 3.25);
    assert.equal(m.snapTime(-2, board), 0);
});

test("flags same-track overlaps only", () => {
    const board = { tracks: 2, clips: [
        { id: "a", track: 1, start: 0, duration: 3 }, { id: "b", track: 1, start: 2, duration: 3 },
        { id: "c", track: 2, start: 0, duration: 3 }, { id: "d", track: 1, start: 5, duration: 1 }] };
    assert.deepEqual([...m.overlapping(board)].sort(), ["a", "b"]);
});

test("splits image names into /view parts", () => {
    assert.deepEqual(m.imageUrlParts("storyboard/x/a.png"), { filename: "a.png", subfolder: "storyboard/x", type: "input" });
    assert.deepEqual(m.imageUrlParts("a.png"), { filename: "a.png", subfolder: "", type: "input" });
});

test("keeps the board's song clip and places it on the board", () => {
    const board = m.parseBoard(JSON.stringify({ clips: [], audio: { file: "storyboard/song.mp3", start: 28.9, duration: 40, offset: 2 } }));
    assert.deepEqual(board.audio, { file: "storyboard/song.mp3", start: 28.9, duration: 40, offset: 2 });
    assert.equal(JSON.parse(m.serializeBoard(board)).audio.offset, 2);
    assert.equal("audio" in JSON.parse(m.serializeBoard(m.emptyBoard())), false);
    assert.equal(m.parseBoard(JSON.stringify({ clips: [], audio: { file: "" } })).audio, null);
    assert.deepEqual(m.songSpan(board.audio, 300), { offset: 2, start: 28.9, length: 40, end: 42 });
    assert.equal(m.songSpan({ file: "a", start: 10, duration: 0, offset: 0 }, 70).length, 60);
    assert.equal(m.songSpan({ file: "a", start: 10, duration: 0, offset: 0 }, 0).length, Infinity);
    assert.equal(m.songSpan(null), null);
});

test("computes normalised peaks over a trimmed window", () => {
    const left = new Float32Array(400), right = new Float32Array(400);
    right[150] = -0.5; left[390] = 0.25; left[50] = 1;
    assert.deepEqual(m.computePeaks([left, right], 100, { perSecond: 1 }).peaks, [1, 0.5, 0, 0.25]);
    const part = m.computePeaks([left, right], 100, { start: 1, duration: 2, perSecond: 1 });
    assert.equal(part.duration, 2);
    assert.deepEqual(part.peaks, [1, 0]);
});

test("the preview shows the top-track clip under the playhead", () => {
    const board = { tracks: 3, clips: [
        { id: "a", track: 1, start: 0, duration: 6 },
        { id: "b", track: 3, start: 2, duration: 2 },
    ] };
    assert.equal(m.clipAt(board, 1).id, "a");
    assert.equal(m.clipAt(board, 2).id, "b");
    assert.equal(m.clipAt(board, 4).id, "a");
    assert.equal(m.clipAt(board, 6), null);
});

test("marks clips rendered from the queue history, from any tab", () => {
    const clip = (id, prompt, render = true) => ({ id, track: 1, start: 0, duration: 3, image: "", prompt, render });
    const used = { version: 1, tracks: 1, clips: [clip("a", "one"), clip("b", "two"), clip("c", "three")] };
    const run = (at, ids, status = "success", node = "7") => ({
        prompt: [1, "p", { [node]: { class_type: "ApexStoryboardEditor", inputs: { storyboard: JSON.stringify(used) } } }],
        outputs: { [node]: { apex_storyboard_rendering: ids } },
        status: { status_str: status, completed: status === "success", messages: [["execution_success", { timestamp: at }]] },
    });
    // b was edited after it was queued; c was not in the queue.
    const board = m.parseBoard(JSON.stringify({ clips: [clip("a", "one"), clip("b", "two!"), clip("c", "three")] }));
    const found = m.renderedFromHistory(board, { p1: run(100, ["a", "b"]), bad: run(200, ["c"], "error"), other: run(300, ["c"], "success", "8") }, 7);
    assert.deepEqual(found, { ids: ["a"], rendered: { prompt_id: "p1", at: 100 } });
    // Already taken in: nothing new, so a clip marked green again by hand stays green.
    board.rendered = found.rendered;
    assert.equal(m.renderedFromHistory(board, { p1: run(100, ["a", "b"]) }, 7), null);
    // Subgraph execution ids match by the last part; the board keeps and saves the mark.
    assert.deepEqual(m.renderedFromHistory(board, { p2: run(150, ["c"], "success", "40:7") }, 7).ids, ["c"]);
    assert.deepEqual(JSON.parse(m.serializeBoard(m.parseBoard(m.serializeBoard(board)))).rendered, { prompt_id: "p1", at: 100 });
    // A newer run of another board with the same node id matches no clip: the board is left alone.
    const elsewhere = { ...run(400, ["a"]), prompt: [1, "p", { 7: { inputs: { storyboard: JSON.stringify({ clips: [clip("a", "other")] }) } } }] };
    assert.equal(m.renderedFromHistory(board, { p4: elsewhere }, 7), null);
});

test("matches Timeline saves to queued clips by start time, the lane only breaking a tie", () => {
    const clip = (id, track, start, prompt = "p") => ({ id, track, start, duration: 3, image: "", prompt, render: true });
    const used = m.parseBoard(JSON.stringify({ clips: [clip("a", 1, 0), clip("b", 2, 3), clip("c", 3, 3), clip("d", 1, 6)] }));
    const board = m.parseBoard(JSON.stringify({ clips: [clip("a", 1, 0), clip("b", 2, 3), clip("c", 3, 3), clip("d", 1, 6, "edited")] }));
    // a: only clip at 0 s; c: two clips at 3 s, lane 2 (0-based) is track 3; d was edited after queueing.
    assert.deepEqual(m.placedClipIds(board, used, [{ track: 0, start: 0 }, { track: 2, start: 3 }, { track: 0, start: 6 }]), ["a", "c"]);
    assert.deepEqual(m.placedClipIds(board, used, [{ track: 9, start: 3 }, { start: "x" }]), []);
});

test("a stopped queue marks only the clips a Timeline saved", () => {
    const clip = (id, start) => ({ id, track: 1, start, duration: 3, image: "", prompt: id, render: true });
    const used = { version: 1, tracks: 1, clips: [clip("a", 0), clip("b", 3), clip("c", 6)] };
    const stopped = (placed) => ({
        prompt: [1, "p", { "7": { class_type: "ApexStoryboardEditor", inputs: { storyboard: JSON.stringify(used) } } }],
        outputs: { "7": { apex_storyboard_rendering: ["a", "b", "c"] }, "6908.0.0.0_9": { apex_timeline_placed: placed } },
        status: { status_str: "error", completed: false, messages: [["execution_interrupted", { timestamp: 500 }]] },
    });
    const board = m.parseBoard(JSON.stringify(used));
    assert.deepEqual(m.renderedFromHistory(board, { s: stopped([{ track: 0, start: 0 }, { track: 0, start: 3 }]) }, 7),
        { ids: ["a", "b"], rendered: { prompt_id: "s", at: 500 } });
    // Nothing saved before it stopped: the board is left alone.
    assert.equal(m.renderedFromHistory(board, { s: stopped([]) }, 7), null);
});

test("layout settings default sensibly, clamp, and are saved only when changed", () => {
    assert.deepEqual(m.parseLayout(null), { template: null, min: 2, max: 4, limit: 15, random: false, seed: 1, beat: true, bpm: 0, phase: 0 });
    const odd = m.parseLayout({ template: "nope", min: 30, max: 1, bpm: 999, beat: false });
    assert.equal(odd.template, null);
    assert.equal(odd.min, 15);
    assert.equal(odd.max, 15);
    assert.equal(odd.bpm, 0);
    assert.equal(odd.beat, false);
    const plain = m.parseBoard(JSON.stringify({ clips: [] }));
    assert.equal("layout" in JSON.parse(m.serializeBoard(plain)), false);
    plain.layout = m.parseLayout({ template: "story", bpm: 96 });
    assert.equal(JSON.parse(m.serializeBoard(m.parseBoard(m.serializeBoard(plain)))).layout.template, "story");
});

test("seeded lengths repeat for the same seed and stay inside min..max", () => {
    const layout = m.parseLayout({ random: true, seed: 42, min: 2, max: 6 });
    const a = [0, 1, 2, 3].map(n => m.nthLength(layout, n)), b = [0, 1, 2, 3].map(n => m.nthLength(layout, n));
    assert.deepEqual(a, b);
    assert.ok(a.every(v => v >= 2 && v <= 6));
    assert.equal(m.nthLength(m.parseLayout({ min: 2, max: 4 }), 5), 3);  // random off: the middle (3 s, as before)
});

test("a template keeps pictures and prompts in role order, fills the song and only greens what moved", () => {
    const clip = (id, track, start, image, extra = {}) => ({ id, track, start, duration: 3, image, prompt: "", render: false, ...extra });
    const board = m.parseBoard(JSON.stringify({ audio: { file: "s.mp3", start: 10, duration: 40, offset: 0 }, clips: [
        clip("sing1", 1, 0, "sing.png"), clip("beach", 2, 3, "beach.png"), clip("sing2", 1, 6, "sing.png"),
        clip("old", 2, 9, "", { auto: true, render: true }), clip("crowd", 3, 12, "", { prompt: "a crowd" })] }));
    const layout = m.parseLayout({ template: "alternating", beat: false, min: 2, max: 6 });
    const out = m.arrangeBoard(board, layout, { fps: 24, songEnd: 40 });
    const ids = out.map(c => c.id);
    assert.equal(ids.includes("old"), false);  // an empty clip from an earlier layout is made again
    assert.deepEqual(ids.filter(id => !out.find(c => c.id === id).auto), ["sing1", "beach", "sing2", "crowd"]);
    assert.deepEqual(out.slice(0, 4).map(c => c.track), [1, 2, 1, 3]);
    for (let i = 1; i < out.length; i++) assert.ok(Math.abs(out[i].start - (out[i - 1].start + out[i - 1].duration)) < 1e-6);
    assert.ok(Math.abs(out.at(-1).start + out.at(-1).duration - 40) < 1e-6);
    assert.ok(out.every(c => Math.abs(c.duration * 24 - Math.round(c.duration * 24)) < 1e-6));
    assert.equal(out[0].render, true);  // 3 s -> 4 s: moved, so green
    assert.equal(m.movedRenderedCount(board.clips, out), 4);
    // The same layout again changes nothing, so nothing new turns green.
    const again = m.arrangeBoard({ ...board, clips: out.map(c => ({ ...c, render: false })) }, layout, { fps: 24, songEnd: 40 });
    assert.equal(again.filter(c => !c.auto && c.render !== false).length, 0);
    assert.deepEqual(m.arrangeBoard(board, m.parseLayout({}), {}).map(c => c.id), board.clips.map(c => c.id));
});

test("cuts land on the beat of the song where it sits on the board", () => {
    const board = m.parseBoard(JSON.stringify({ audio: { file: "s.mp3", start: 1.0, duration: 30, offset: 2 }, clips: [] }));
    const layout = m.parseLayout({ template: "fast", bpm: 120, phase: 1.25, beat: true, random: true, seed: 9, min: 1, max: 4 });
    const out = m.arrangeBoard(board, layout, { fps: 24, songEnd: 32 });
    // Beats: board time 2 + (1.25 - 1.0) + k * 0.5, i.e. x.25 and x.75. Every cut but the last (end of song) is on one.
    for (const c of out.slice(0, -1)) {
        const end = c.start + c.duration, k = (end - 2.25) / 0.5;
        assert.ok(Math.abs(k - Math.round(k)) * 0.5 <= 0.5 / 24 + 1e-6, `cut at ${end}`);
    }
    assert.equal(out[0].start, 2);
});

test("detects the tempo and first beat of a click track", () => {
    const rate = 22050, secs = 30, data = new Float32Array(rate * secs);
    for (let b = 0.25; b < secs; b += 0.5) for (let j = 0; j < 400; j++) data[Math.round(b * rate) + j] = Math.sin(j / 3) * Math.exp(-j / 80);
    const tempo = m.detectTempo([data], rate);
    assert.ok(Math.abs(tempo.bpm - 120) < 1, `bpm ${tempo.bpm}`);
    assert.ok(Math.abs(tempo.phase - 0.25) < 0.04, `phase ${tempo.phase}`);
    assert.equal(m.detectTempo([new Float32Array(rate)], rate), null);
});

test("Get images fills a track's empty clips, skips pictures already on the board, and replaces only input pictures", () => {
    const clip = (id, start, image = "", extra = {}) => ({ id, track: 2, start, duration: 3, image, prompt: "", render: false, ...extra });
    const board = m.parseBoard(JSON.stringify({ clips: [clip("a", 0, "mine.png"), clip("b", 3), clip("c", 6)] }));
    let r = m.applyIncomingImages(board, ["mine.png", "x.png", "y.png", "z.png"], "fill", () => 2.5, 2);
    assert.deepEqual(r, { added: 1, filled: 2, replaced: 0, skipped: 1 });
    assert.deepEqual(board.clips.map(c => c.image), ["mine.png", "x.png", "y.png", "z.png"]);
    assert.equal(board.clips[3].start, 9);
    assert.equal(board.clips[3].duration, 2.5);
    assert.equal(board.clips[0].render, false);  // a hand-picked picture is never touched
    // Fetching the same pictures again adds nothing.
    assert.equal(m.applyIncomingImages(board, ["x.png", "y.png"], "fill", undefined, 2).skipped, 2);
    // Replace swaps the pictures that came from the input, in time order; mine.png stays.
    board.clips.forEach(c => { c.render = false; });
    r = m.applyIncomingImages(board, ["n1.png", "y.png"], "replace", undefined, 2);
    assert.deepEqual(r, { added: 0, filled: 0, replaced: 1, skipped: 0 });
    assert.deepEqual(board.clips.map(c => c.image), ["mine.png", "n1.png", "y.png", "z.png"]);
    assert.deepEqual(board.clips.map(c => c.render), [false, true, false, false]);
});

test("each track socket fills only its own track", () => {
    const clip = (id, track, start) => ({ id, track, start, duration: 3, image: "", prompt: "", render: true });
    const board = m.parseBoard(JSON.stringify({ clips: [clip("v1a", 1, 0), clip("v2a", 2, 3), clip("v1b", 1, 6)] }));
    const r = m.applyIncomingImages(board, ["sheet.png", "sheet2.png", "extra.png"], "fill", () => 3, 1);
    assert.deepEqual(r, { added: 1, filled: 2, replaced: 0, skipped: 0 });
    assert.deepEqual(board.clips.map(c => [c.id.length > 4 ? "new" : c.id, c.track, c.image]),
        [["v1a", 1, "sheet.png"], ["v2a", 2, ""], ["v1b", 1, "sheet2.png"], ["new", 1, "extra.png"]]);
    assert.equal(board.clips[3].start, 9);  // after the last V1 clip
});

test("a board can extend the clip limit and retain it across reloads", () => {
    const board = m.parseBoard(JSON.stringify({ clips: [], layout: { limit: 20, min: 10, max: 20, template: "performance" } }));
    assert.equal(m.addClip(board, { duration: 24 }).duration, 20);
    const saved = m.parseBoard(m.serializeBoard(board));
    assert.equal(saved.layout.limit, 20);
    assert.equal(m.arrangeBoard(saved, saved.layout, { songEnd: 20 })[0].duration, 20);
    assert.equal(m.clampDuration(25, 12), 12);
    assert.equal(m.addClip(m.emptyBoard(), { duration: 24 }).duration, 15);
});
