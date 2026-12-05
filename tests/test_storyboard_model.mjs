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
