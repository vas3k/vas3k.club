// Adapted from Inline Text Attachment by Roy van Kaathoven.
const allowedTypes = [
    "image/jpeg", "image/png", "image/webp", "image/jpg", "image/gif",
    "video/mp4", "video/quicktime",
];

async function upload(file) {
    const data = new FormData();
    const extension = file.name?.match(/\.([^.]+)$/)?.[1] || "png";
    data.append("media", file, `image-${Date.now()}.${extension}`);
    data.append("code", window.imageUploadCode);

    const response = await fetch(window.imageUploadUrl, {
        method: "POST",
        headers: { Accept: "application/json" },
        body: data,
    });
    if (!response.ok) throw new Error(response.statusText);
    const { uploaded } = await response.json();
    const url = Array.isArray(uploaded) ? uploaded[0] : uploaded;
    if (typeof url !== "string" || !url.trim()) throw new Error("Missing upload URL");
    return `![](${url})`;
}

function isTableRow(line) {
    const trimmed = line.trim();
    return trimmed.startsWith("|") && trimmed.indexOf("|", 1) > 0;
}

function insertInEditor(cm) {
    const placeholder = "![Загружаю файл...]()";
    const start = cm.getCursor("from");
    const inTable = isTableRow(cm.getLine(start.line));
    let end;
    let suffixEnd;

    cm.operation(() => {
        cm.replaceSelection(placeholder, "end");
        end = cm.getCursor();
        if (!inTable) {
            cm.triggerOnKeyDown(new KeyboardEvent("keydown", { key: "Enter", keyCode: 13 }));
        }
        suffixEnd = cm.getCursor();
    });

    const marker = cm.markText(start, end);
    const suffix = cm.getRange(end, suffixEnd);
    const suffixMarker = cm.markText(end, suffixEnd);

    return (replacement) => {
        const range = marker.find();
        const suffixRange = suffixMarker.find();
        marker.clear();
        suffixMarker.clear();
        if (!range || cm.getRange(range.from, range.to) !== placeholder) return;

        if (replacement) {
            cm.replaceRange(replacement, range.from, range.to);
        } else {
            const removeTo = suffixRange && cm.getRange(suffixRange.from, suffixRange.to) === suffix
                ? suffixRange.to
                : range.to;
            cm.replaceRange("", range.from, removeTo);
        }
    };
}

function insertInTextarea(input, placeholder) {
    const lineStart = input.value.lastIndexOf("\n", input.selectionStart - 1) + 1;
    const lineEnd = input.value.indexOf("\n", input.selectionEnd);
    const currentLine = input.value.slice(lineStart, lineEnd < 0 ? input.value.length : lineEnd);
    const suffix = isTableRow(currentLine) ? "" : "\n";
    const token = `${placeholder}${suffix}`;
    input.setRangeText(token, input.selectionStart, input.selectionEnd, "end");
    input.dispatchEvent(new Event("input", { bubbles: true }));

    return (replacement) => {
        const start = input.value.indexOf(token);
        if (start < 0) return;
        const end = start + token.length;
        const atEnd = input.selectionStart === end && input.selectionEnd === end;
        input.setRangeText(replacement ? `${replacement}${suffix}` : "", start, end, atEnd ? "end" : "preserve");
        input.dispatchEvent(new Event("input", { bubbles: true }));
    };
}

export function attachUploads(input, fileInput, cm) {
    const pending = new Set();
    let uploadNumber = 0;

    function insertPlaceholder() {
        if (cm) return insertInEditor(cm);

        // Native textareas have no markers. Give each pending upload a unique placeholder.
        let placeholder;
        do {
            placeholder = `![Загружаю файл №${++uploadNumber}...]()`;
        } while (input.value.includes(placeholder));
        return insertInTextarea(input, placeholder);
    }

    function uploadFiles(files, dropEvent) {
        const accepted = Array.from(files).filter((file) => allowedTypes.includes(file?.type));
        if (!accepted.length) return false;

        if (dropEvent) {
            cm.setCursor(cm.coordsChar({ left: dropEvent.clientX, top: dropEvent.clientY }, "window"));
        }
        for (const file of accepted) {
            const replace = insertPlaceholder();
            pending.add(replace);
            upload(file)
                .catch(() => "Ошибка при загрузке файла :(")
                .then((text) => {
                    if (pending.delete(replace)) replace(text);
                });
        }
        return true;
    }

    function drop(editor, event) {
        if (uploadFiles(event.dataTransfer.files, event)) {
            event.preventDefault();
            event.stopPropagation();
        }
    }

    function paste(editor, event) {
        const clipboard = event.clipboardData;
        if (!clipboard) return;
        const files = clipboard.files?.length
            ? clipboard.files
            : Array.from(clipboard.items || [], (item) => item.getAsFile());
        if (uploadFiles(files)) event.preventDefault();
    }

    function selectFile() {
        if (uploadFiles(fileInput.files)) (cm || input).focus();
        fileInput.value = "";
    }

    if (fileInput) {
        fileInput.accept = allowedTypes.join();
        fileInput.addEventListener("change", selectFile);
    }
    cm?.on("paste", paste);
    cm?.on("drop", drop);

    return () => {
        // A reply draft can outlive its editor. Remove unfinished placeholders before saving it.
        for (const replace of pending) replace("");
        pending.clear();
        cm?.off("paste", paste);
        cm?.off("drop", drop);
        fileInput?.removeEventListener("change", selectFile);
    };
}
