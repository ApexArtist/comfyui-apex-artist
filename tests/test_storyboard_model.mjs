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

test("finds the linked audio file through reroutes, with Apex Audio trims", () => {
    const load = { id: 1, type: "LoadAudio", widgets: [{ name: "audio", value: "song.mp3" }] };
    const apex = { id: 2, type: "ApexAudio", inputs: [{ name: "audio", link: null }], widgets: [
        { name: "audio_file", value: "music/song.wav" }, { name: "start_seconds", value: 12.5 }, { name: "duration_seconds", value: 40 }] };
    const reroute = { id: 3, type: "Reroute", inputs: [{ link: 30 }] };
    const editor = link => ({ id: 9, inputs: [{ name: "audio", link }] });
    const graph = { links: { 10: { origin_id: 1 }, 20: { origin_id: 2 }, 30: { origin_id: 1 }, 31: { origin_id: 3 }, 40: { origin_id: 4 } },
        getNodeById: id => ({ 1: load, 2: apex, 3: reroute, 4: { id: 4, type: "TrimAudioDuration" } })[id] };
    assert.deepEqual(m.audioSource(graph, editor(10)), { filename: "song.mp3", start: 0, duration: 0 });
    assert.deepEqual(m.audioSource(graph, editor(31)), { filename: "song.mp3", start: 0, duration: 0 });
    assert.deepEqual(m.audioSource(graph, editor(20)), { filename: "music/song.wav", start: 12.5, duration: 40 });
    assert.equal(m.audioSource(graph, editor(40)), null);
    assert.equal(m.audioSource(graph, editor(null)), null);
    apex.inputs[0].link = 99;
    assert.equal(m.audioSource(graph, editor(20)), null);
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
