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

function insertInEditor(cm) {
    const placeholder = "![Загружаю файл...]()";
    const start = cm.getCursor("from");
    cm.replaceSelection(placeholder, "end");
    const marker = cm.markText(start, cm.getCursor());

    return (replacement) => {
        const range = marker.find();
        marker.clear();
        if (range && cm.getRange(range.from, range.to) === placeholder) {
            cm.replaceRange(replacement, range.from, range.to);
        }
    };
}

function insertInTextarea(input, placeholder) {
    input.setRangeText(placeholder, input.selectionStart, input.selectionEnd, "end");
    input.dispatchEvent(new Event("input", { bubbles: true }));

    return (replacement) => {
        const start = input.value.indexOf(placeholder);
        if (start < 0) return;
        const end = start + placeholder.length;
        const atEnd = input.selectionStart === end && input.selectionEnd === end;
        input.setRangeText(replacement, start, end, atEnd ? "end" : "preserve");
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
