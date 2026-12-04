// Resolve a widget input that is fed by a link to the plain string it carries in the browser graph.
// Only simple sources are followed (reroutes and primitive string nodes); computed values return null so callers
// keep the widget's stored value until a run reports the real name.
const STRING_SOURCES = new Set(["PrimitiveString", "PrimitiveStringMultiline", "PrimitiveNode"]);

function linkById(graph, id) {
    if (!graph || id == null) return null;
    if (typeof graph.getLink === "function") {
        const link = graph.getLink(id);
        if (link) return link;
    }
    const links = graph.links;
    return links instanceof Map ? links.get(id) ?? null : links?.[id] ?? null;
}

export function linkedStringValue(graph, node, inputName, maxHops = 16) {
    let linkId = node?.inputs?.find(input => input.name === inputName)?.link;
    for (let hop = 0; linkId != null && hop < maxHops; hop++) {
        const link = linkById(graph, linkId);
        const origin = link && graph.getNodeById?.(link.origin_id);
        if (!origin) return null;
        if (origin.type === "Reroute") {
            linkId = origin.inputs?.[0]?.link;
            continue;
        }
        if (!STRING_SOURCES.has(origin.type)) return null;
        const widget = origin.widgets?.find(item => item.name === "value") ?? origin.widgets?.[0];
        if (!widget || typeof widget.value !== "string") return null;
        const fed = origin.inputs?.find(input => input.widget?.name === widget.name || input.name === widget.name);
        if (fed?.link != null) {
            linkId = fed.link;
            continue;
        }
        return widget.value;
    }
    return null;
}

// Copy a linked project name into the node's own widget. Returns true when the widget changed.
export function syncLinkedWidget(graph, node, inputName) {
    const value = linkedStringValue(graph, node, inputName);
    if (value == null) return false;
    const widget = node.widgets?.find(item => item.name === inputName);
    if (!widget || widget.value === value) return false;
    widget.value = value;
    return true;
}
