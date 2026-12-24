import EasyMDE from "easymde";
import { attachUploads } from "../vendor/inline-attachment";
import { findParentForm, isCommunicationForm, isMobile } from "./utils";

export function createMarkdownEditor(element, options) {
    const mobile = isMobile();
    const editor = new EasyMDE({
        element,
        autoDownloadFontAwesome: false,
        previewImagesInEditor: true,
        spellChecker: false,
        forceSync: true,
        status: false,
        tabSize: 4,
        inputStyle: mobile ? "contenteditable" : "textarea",
        nativeSpellcheck: true,
        styleSelectedText: !mobile,
        ...options,
    });

    if (mobile) {
        editor.codemirror.setOption("autocorrect", true);
        editor.codemirror.setOption("autocapitalize", "sentences");
    }

    editor.codemirror.setOption("singleCursorHeightPerLine", false);
    editor.codemirror.on("change", () => {
        element.dispatchEvent(new Event("input", { bubbles: true }));
    });

    editor.codemirror.addKeyMap({ Home: "goLineLeft", End: "goLineRight" });

    return editor;
}

export function handleFormSubmissionShortcuts(event) {
    if (event.key !== "Enter" || !(event.ctrlKey || event.metaKey) || event.isComposing || event.defaultPrevented) {
        return;
    }

    const form = findParentForm(event.target);
    if (!form || !isCommunicationForm(form)) {
        return;
    }

    event.preventDefault();
    const submitButton = form.querySelector('button[type="submit"], input[type="submit"]');
    if (submitButton?.disabled) return;

    form.requestSubmit(submitButton || undefined);
}

const linkButton = {
    name: "link",
    className: "fas fa-link",
    title: "Вставить ссылку",
    action: ({ codemirror: cm }) => {
        const url = window.prompt("Адрес ссылки")?.trim();
        if (!url) return;

        const label = window.prompt("Текст ссылки", cm.getSelection() || url);
        if (label === null) return;

        const href = url.replaceAll(" ", "%20").replace(/[()]/g, "\\$&");
        cm.replaceSelection(`[${(label.trim() || url).replace(/[\[\]]/g, "\\$&")}](${href})`);
        cm.focus();
    },
};

const tableButton = {
    name: "table",
    className: "fas fa-table",
    title: "Вставить таблицу",
    action: ({ codemirror: cm }) => {
        const size = window.prompt("Размер таблицы: колонки × строки без заголовка", "3 × 2");
        if (!size) return;

        const dimensions = size.trim().match(/^([1-9]\d?)\s*[xх×]\s*([1-9]\d?)$/i);
        if (!dimensions) {
            window.alert("Введи два числа от 1 до 99. Например, 3 × 2.");
            return;
        }

        const [columns, rows] = dimensions.slice(1).map(Number);
        const header = Array.from({ length: columns }, (_, i) => `Колонка ${i + 1}`).join(" | ");
        const row = `|${" Текст |".repeat(columns)}\n`;
        const table = `| ${header} |\n|${" --- |".repeat(columns)}\n${row.repeat(rows)}`;
        cm.replaceRange(`\n\n${table}\n`, cm.getCursor("to"));
        cm.focus();
    },
};

const columnButtons = [2, 3].map((count) => ({
    name: `columns-${count}`,
    title: `${count} колонки`,
    className: "editor-columns",
    icon: "<i></i>".repeat(count),
    action: ({ codemirror: cm }) => {
        const from = cm.getCursor("from");
        const to = cm.getCursor("to");
        const selected = cm.getSelection();
        const before = from.ch ? "\n" : "";
        const after = to.ch < cm.getLine(to.line).length ? "\n" : "";

        cm.replaceSelection(`${before}${"{".repeat(count)}\n${selected}\n${"}".repeat(count)}${after}`);
        if (!selected) {
            cm.setCursor(from.line + before.length + 1, 0);
        }
        cm.focus();
    },
}));

export function createFullMarkdownEditor(element) {
    const fileInputEl = document.createElement("input");
    fileInputEl.type = "file";

    const isPost = Boolean(element.closest(".compose-form-text"));
    const uploadButton = {
        name: isPost ? "image" : "upload-file",
        className: isPost ? "fas fa-image" : "fa fa-paperclip",
        title: "Загрузить картинку",
        action: () => fileInputEl.click(),
    };
    const editor = createMarkdownEditor(element, {
        autosave: { enabled: false },
        unorderedListStyle: isPost ? "-" : "*",
        toolbar: isPost ? [
            "heading", "bold", "italic", "strikethrough", "quote",
            "|",
            uploadButton, linkButton, "unordered-list", tableButton, "code",
            "|",
            ...columnButtons,
        ] : [
            "bold", "italic", "heading", "quote", "|",
            "unordered-list", "link", "image", uploadButton, "code",
        ],
    });

    attachUploads(element, fileInputEl, editor.codemirror);

    // The browser can restore the textarea after CodeMirror initializes on back navigation.
    setTimeout(() => {
        if (element.value && !editor.codemirror.getValue()) {
            editor.codemirror.setValue(element.value);
        }
    }, 50);

    return editor;
}
