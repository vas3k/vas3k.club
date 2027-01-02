// CodeMirror keeps the textarea in sync.
export function markdownSelection(input, cm, wholeLines = false) {
    const value = input.value;
    let start = cm ? cm.indexFromPos(cm.getCursor("from")) : input.selectionStart;
    let end = cm ? cm.indexFromPos(cm.getCursor("to")) : input.selectionEnd;
    if (wholeLines) {
        if (end > start && value[end - 1] === "\n") end--;
        start = value.slice(0, start).lastIndexOf("\n") + 1;
        const newline = value.indexOf("\n", end);
        end = newline < 0 ? value.length : newline;
    }

    return {
        start,
        text: value.slice(start, end),
        replace(markdown, cursor = markdown.length) {
            if (cm) {
                cm.operation(() => {
                    cm.replaceRange(markdown, cm.posFromIndex(start), cm.posFromIndex(end));
                    cm.setCursor(cm.posFromIndex(start + cursor));
                });
                cm.focus();
            } else {
                input.setRangeText(markdown, start, end, "end");
                input.setSelectionRange(start + cursor, start + cursor);
                input.dispatchEvent(new Event("input", { bubbles: true }));
                input.focus();
            }
        },
    };
}

export function insertSpoiler(input, cm) {
    const { text, start, replace } = markdownSelection(input, cm);
    if (text) {
        replace(text.replace(/^.+$/gm, ">!$&!<"));
        return;
    }

    const left = input.value.slice(0, start);
    const right = input.value.slice(start);
    const before = !left || left.endsWith("\n\n") ? "" : left.endsWith("\n") ? "\n" : "\n\n";
    const after = !right || right.startsWith("\n\n") ? "" : right.startsWith("\n") ? "\n" : "\n\n";
    replace(before + ">! " + after, before.length + 3);
}
