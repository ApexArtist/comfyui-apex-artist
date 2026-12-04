import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const source = await readFile(new URL("../web/apex_timeline_link.js", import.meta.url), "utf8");
const { linkedStringValue, syncLinkedWidget } = await import(
    `data:text/javascript;base64,${Buffer.from(source).toString("base64")}`
);

function graph(nodes, links, useMap = false) {
    const byId = new Map(nodes.map(node => [node.id, node]));
    const table = useMap ? new Map(links.map(link => [link.id, link])) : Object.fromEntries(links.map(link => [link.id, link]));
    return { links: table, getNodeById: id => byId.get(id) ?? null };
}

function timeline(link, value = "Christmas Tonight - H3 version 23") {
    return { id: 6841, type: "ApexTimelineEditor", inputs: [{ name: "project_name", link }],
        widgets: [{ name: "project_name", value }] };
}

test("follows a reroute to a typed project name box", () => {
    const box = { id: 1, type: "PrimitiveString", inputs: [{ name: "value", widget: { name: "value" }, link: null }],
        widgets: [{ name: "value", value: "A Light We Leave Behind - H3 v26 test" }] };
    const reroute = { id: 2, type: "Reroute", inputs: [{ name: "", link: 10 }] };
    const node = timeline(11);
    const g = graph([box, reroute, node], [{ id: 10, origin_id: 1 }, { id: 11, origin_id: 2 }]);
    assert.equal(linkedStringValue(g, node, "project_name"), "A Light We Leave Behind - H3 v26 test");
    assert.equal(syncLinkedWidget(g, node, "project_name"), true);
    assert.equal(node.widgets[0].value, "A Light We Leave Behind - H3 v26 test");
    assert.equal(syncLinkedWidget(g, node, "project_name"), false);
});

test("works with Map link tables and multiline primitives", () => {
    const box = { id: 1, type: "PrimitiveStringMultiline", widgets: [{ name: "value", value: "Song" }] };
    const node = timeline(5);
    assert.equal(linkedStringValue(graph([box, node], [{ id: 5, origin_id: 1 }], true), node, "project_name"), "Song");
});

test("leaves computed or unlinked names alone", () => {
    const format = { id: 1, type: "StringConcatenate", widgets: [{ name: "delimiter", value: " - " }] };
    const node = timeline(5);
    const g = graph([format, node], [{ id: 5, origin_id: 1 }]);
    assert.equal(linkedStringValue(g, node, "project_name"), null);
    assert.equal(syncLinkedWidget(g, node, "project_name"), false);
    assert.equal(node.widgets[0].value, "Christmas Tonight - H3 version 23");
    assert.equal(linkedStringValue(g, timeline(null), "project_name"), null);
});

test("stops on reroute loops", () => {
    const a = { id: 1, type: "Reroute", inputs: [{ link: 2 }] };
    const b = { id: 2, type: "Reroute", inputs: [{ link: 1 }] };
    const node = timeline(1);
    const g = graph([a, b, node], [{ id: 1, origin_id: 1 }, { id: 2, origin_id: 2 }]);
    assert.equal(linkedStringValue(g, node, "project_name"), null);
});
