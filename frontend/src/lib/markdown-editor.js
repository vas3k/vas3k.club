import EasyMDE from "easymde";
import { openLinkDialog } from "../components/LinkDialog";
import { insertSpoiler } from "./markdown-selection";
import { attachMentions } from "./mentions";
import { attachUploads } from "../vendor/inline-attachment";
import { findParentForm, isCommunicationForm, isMobile } from "./utils";

export function createMarkdownEditor(element, options) {
    const mobile = isMobile();
    const editor = new EasyMDE({
        element,
        autoDownloadFontAwesome: false,
        spellChecker: false,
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
    const updateCounter = element.hasAttribute("data-counter") ? setupCounter(element, editor.codemirror) : null;

    // Sync once per operation, even when indenting hundreds of lines.
    editor.codemirror.on("changes", (cm) => {
        cm.save();
        updateCounter?.();
        element.dispatchEvent(new Event("input", { bubbles: true }));
    });

    editor.codemirror.addKeyMap({
        "Ctrl-K": cm => openLinkDialog(element, cm),
        "Cmd-K": cm => openLinkDialog(element, cm),
        Home: "goLineLeft",
        End: "goLineRight",
        Enter: continueMarkdownBlock,
        "Shift-Enter": "newlineAndIndent",
        Tab: (cm) => indentMarkdownBlock(cm, false),
        "Shift-Tab": (cm) => indentMarkdownBlock(cm, true),
    });

    editor.codemirror.constructor.commands.continueMarkdownNewline = (cm) => {
        if (continueMarkdownBlock(cm) === cm.constructor.Pass) {
            cm.execCommand("newlineAndIndentContinueMarkdownList");
        }
    };

    const detachPreviews = previewImages(editor.codemirror);
    const cleanup = editor.cleanup.bind(editor);
    editor.cleanup = () => {
        detachPreviews();
        cleanup();
    };

    return editor;
}

function setupCounter(element, cm) {
    const min = Number(element.dataset.counter || element.getAttribute("minlength"));
    const label = element.dataset.counterLabel || "";
    const counter = document.createElement("span");
    cm.getWrapperElement().after(counter);

    const update = () => {
        const count = element.value.length;
        const extra = count - min;
        let emoji = "💩";
        if (extra >= 500) emoji = "💎🚀👍";
        else if (extra >= 300) emoji = "🚀";
        else if (extra >= 100) emoji = "😎";
        else if (extra >= 0) emoji = "🙂";
        counter.className = extra < 0 ? "markdown-counter bad" : "markdown-counter good";
        counter.textContent = label + emoji + " " + count + (extra < 0 ? " / " + min : "");
    };
    update();
    return update;
}

function parseTrailingImage(cm, line) {
    const tokens = cm.getLineTokens(cm.getLineNumber(line), true);
    const start = tokens.findLastIndex(t => t.type?.includes("image-marker"));
    const end = tokens.findLastIndex(t => t.string.trim());
    if (start === -1 || tokens[start].state.base?.fencedEndRE) return null;
    if (tokens[end]?.string !== ")" || !tokens[end].type?.includes("url")) return null;

    const slice = tokens.slice(start, end + 1);
    if (!slice.every(t => t.type?.includes("image") || t.type?.includes("url"))) return null;

    const openUrl = slice.find(t => t.string === "(" && t.type.includes("url"));
    if (!openUrl) return null;

    const alt = line.text.slice(tokens[start].end + 1, openUrl.start - 1);
    const src = line.text.slice(openUrl.end, tokens[end].start);
    if (!src) return null;

    const solo = !line.text.slice(0, tokens[start].start).trim();
    return { line, alt, src, solo };
}

function previewImages(cm) {
    const previews = new Map();
    const parsedLines = new WeakMap();
    let scannedTo = 0;

    const getImage = (line) => {
        const cached = parsedLines.get(line);
        if (cached?.text === line.text) return cached.image;

        const image = parseTrailingImage(cm, line);
        parsedLines.set(line, { text: line.text, image });
        return image;
    };

    const getScanLimit = () => {
        const count = cm.lineCount();
        if (!cm.getWrapperElement().clientHeight) return count;

        const bottom = Math.min(cm.getViewport().to, cm.lineAtHeight(window.innerHeight, "window") + 1);
        return Math.min(count, bottom + 20);
    };

    const update = (_, changes) => cm.operation(() => {
        const lineCount = cm.lineCount();
        if (changes?.length) {
            const fromLine = changes.reduce((min, { from }) => Math.min(min, from.line), Infinity);
            cm.eachLine(fromLine, lineCount, (line) => {
                parsedLines.delete(line);
            });
        }

        const fullScan = !changes || changes.some(change => change.origin === "setValue");
        const changedTo = changes?.reduce((max, { from, text }) => Math.max(max, from.line + text.length), 0) || 0;
        const limit = fullScan ? lineCount : Math.min(lineCount, Math.max(getScanLimit(), changedTo));

        const blocks = new Map();
        let columns = 0;
        let images = [];
        let lineNo = 0;

        cm.eachLine((line) => {
            if (lineNo >= limit && !columns) return true;
            lineNo++;

            const text = line.text.trim();
            if (!text) return;

            if (text === "{{" || text === "{{{") {
                columns = text.length;
                images = [];
                return;
            }

            if (columns && text === "}".repeat(columns)) {
                if (images.length) {
                    for (const image of images) blocks.delete(image.line);
                    blocks.set(line, { columns, images });
                }
                columns = 0;
                return;
            }

            const image = text.endsWith(")") && text.includes("![") && text.includes("](")
                ? getImage(line)
                : null;
            if (!image) {
                columns = 0;
                return;
            }

            blocks.set(line, { columns: 0, images: [image] });
            if (columns && image.solo) images.push(image);
            else columns = 0;
        });

        scannedTo = lineNo;

        for (const [line, { columns, images }] of blocks) {
            const key = JSON.stringify([columns, ...images.map(image => image.line.text)]);
            const current = previews.get(line);
            if (current?.key === key) continue;

            current?.widget.clear();
            const grid = document.createElement("div");
            grid.className = columns ? `text-columns text-columns-${columns}` : "editor-image-preview";
            const widget = cm.addLineWidget(line, grid);
            for (const { src, alt } of images) {
                const img = document.createElement("img");
                img.alt = alt;
                img.draggable = false;
                img.loading = "lazy";
                img.onload = img.onerror = () => {
                    if (grid.isConnected) widget.changed();
                };
                img.src = src;
                if (columns) grid.appendChild(document.createElement("div")).append(img);
                else grid.append(img);
            }
            previews.set(line, { key, widget });
        }

        for (const [line, preview] of previews) {
            if (blocks.has(line)) continue;
            const currentLine = cm.getLineNumber(line);
            if (currentLine !== null && currentLine >= scannedTo) continue;
            preview.widget.clear();
            previews.delete(line);
        }
    });

    const onViewport = () => {
        if (scannedTo >= cm.lineCount()) return;
        if (getScanLimit() > scannedTo) update(cm, []);
    };

    cm.on("changes", update);
    cm.on("viewportChange", onViewport);
    window.addEventListener("scroll", onViewport, { passive: true });
    window.addEventListener("resize", onViewport, { passive: true });
    update();

    return () => {
        cm.off("changes", update);
        cm.off("viewportChange", onViewport);
        window.removeEventListener("scroll", onViewport);
        window.removeEventListener("resize", onViewport);
    };
}

function markdownBlock(cm, line) {
    const text = cm.getLine(line);
    const ch = text.search(/\S/);
    if (ch < 0 || !/formatting-(quote|list)/.test(cm.getTokenTypeAt({ line, ch: ch + 1 }))) return null;

    // CodeMirror treats even a line starting with an inline spoiler as a quote.
    let quote = text.match(/^\s*(?:>!? ?)+/)?.[0] || "";
    if (text.includes("!<")) quote = quote.replace(/>! ?$/, "");

    const [, indent, item = ""] = text.slice(quote.length).match(/^(\s*)([-*+](?: \[[ xX]\])? |\d+[.)] )?/);
    const prefix = quote + indent + item;
    const width = cm.constructor.countColumn(indent, null, cm.getOption("tabSize"));
    return { quote, indent, item, width, prefix, body: text.slice(prefix.length) };
}

function continueMarkdownBlock(cm) {
    if (cm.somethingSelected() || cm.listSelections().length > 1) return cm.constructor.Pass;
    const { line, ch } = cm.getCursor();
    const block = markdownBlock(cm, line);
    if (!block || ch < block.prefix.length) return cm.constructor.Pass;

    const { quote, indent, item, body } = block;
    if (!body && item && indent) {
        if (!quote && !/^\d/.test(item)) return cm.execCommand("indentLess");
        return indentMarkdownBlock(cm, true);
    }
    if (!quote) {
        if (!item && body.startsWith(">!")) return cm.execCommand("newlineAndIndent");

        // A quote inside a list continues under the text of the same item.
        if (item && body.startsWith("> ")) {
            return cm.replaceSelection("\n" + indent + " ".repeat(item.length) + "> ", "end");
        }
        return cm.constructor.Pass;
    }

    if (!body) {
        const parent = item ? quote : quote.replace(/>!? ?$/, "");
        cm.replaceRange(parent.trim() ? parent : "\n", { line, ch: 0 }, { line, ch });
    } else {
        const next = item.replace(/^\d+/, (n) => String(Number(n) + 1)).replace(/\[x\]/i, "[ ]");
        cm.replaceSelection("\n" + quote + indent + next, "end");
    }
}

function indentMarkdownBlock(cm, outdent) {
    if (cm.listSelections().length > 1) return cm.constructor.Pass;
    const start = cm.getCursor("from").line;
    const to = cm.getCursor("to");
    const end = to.ch || to.line === start ? to.line : to.line - 1;
    const first = markdownBlock(cm, start);
    if (!first) return cm.constructor.Pass;
    if (!first.quote && !first.item) return;

    // Without a parent item, indenting a list would turn it into a code block.
    if (!outdent && first.item) {
        const parent = start > 0 && markdownBlock(cm, start - 1);
        if (!parent?.item || parent.quote !== first.quote || parent.width < first.width) return;
    }
    if (!first.quote && !/^\d/.test(first.item)) return cm.constructor.Pass;

    const delta = cm.getOption("indentUnit") * (outdent ? -1 : 1);
    let number = 1;
    if (/^\d/.test(first.item)) {
        // Continue a sibling list at the target depth, or start a new one at 1.
        const target = Math.max(0, first.width + delta);
        for (let i = start - 1; i >= 0; i--) {
            const prev = markdownBlock(cm, i);
            if (!prev || prev.quote !== first.quote || prev.width < target) break;
            if (prev.width === target) {
                number = parseInt(prev.item, 10) + 1 || 1;
                break;
            }
        }
    }

    for (let line = start; line <= end; line++) {
        const block = markdownBlock(cm, line);
        if (!block || (!block.quote && !block.item)) continue;
        const { quote, indent, item, width } = block;

        if (!item) {
            const replacement = outdent ? quote.replace(/>!? ?$/, "") : quote + "> ";
            cm.replaceRange(replacement, { line, ch: 0 }, { line, ch: quote.length });
            continue;
        }

        if (outdent && !indent) continue;
        const marker = item.replace(/^\d+/, () => String(number++));
        const ch = quote.length + indent.length;
        if (marker !== item) cm.replaceRange(marker, { line, ch }, { line, ch: ch + item.length });
        if (quote) {
            cm.replaceRange(" ".repeat(Math.max(0, width + delta)), { line, ch: quote.length }, { line, ch });
        } else {
            cm.indentLine(line, delta);
        }
    }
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
    action: editor => openLinkDialog(editor.element, editor.codemirror),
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

const insertButton = {
    name: "insert-button",
    className: "fas fa-button",
    title: "Кнопка",
    action: editor => openLinkDialog(editor.element, editor.codemirror, "button"),
};

const spoilerButton = {
    name: "spoiler",
    title: "Спойлер",
    className: "fas fa-eye-slash",
    action: editor => insertSpoiler(editor.element, editor.codemirror),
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

function setupArticleTitle(title, cm, signal) {
    title.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !event.isComposing) {
            event.preventDefault();
            cm.focus();
        }
    }, { signal });
    title.addEventListener("input", () => {
        if (title.value.includes("\n")) {
            title.value = title.value.replace(/\n+/g, " ");
        }
    }, { signal });

    if (!window.CSS?.supports?.("field-sizing: content")) {
        const fit = () => {
            title.style.height = "auto";
            title.style.height = title.scrollHeight + "px";
        };
        fit();
        title.addEventListener("input", fit, { signal });
        window.addEventListener("resize", fit, { signal });
    }
}

export function createFullMarkdownEditor(element) {
    const fileInputEl = document.createElement("input");
    fileInputEl.type = "file";

    const postField = element.closest(".compose-form-text");
    const uploadButton = {
        name: "image",
        className: "fas fa-image",
        title: "Загрузить картинку",
        action: () => fileInputEl.click(),
    };
    const editor = createMarkdownEditor(element, {
        autosave: { enabled: false },
        unorderedListStyle: "-",
        toolbar: postField?.classList.contains("compose-form-comment-template") ? false : [
            "heading", "bold", "italic", "strikethrough", "quote",
            "|",
            uploadButton, linkButton, "unordered-list",
            ...(postField ? [tableButton, "code", insertButton, spoilerButton, "|", ...columnButtons] : ["code"]),
        ],
    });

    const listeners = new AbortController();
    const { signal } = listeners;
    const sheet = element.closest(".article-sheet");
    const title = sheet?.querySelector(".article-title");
    if (title) setupArticleTitle(title, editor.codemirror, signal);

    const cover = sheet?.querySelector(".article-image");
    if (cover) {
        const image = cover.querySelector("img");
        const picker = cover.querySelector("input[type=file]");
        const original = image.getAttribute("src");
        const release = () => {
            if (image.src.startsWith("blob:")) URL.revokeObjectURL(image.src);
        };
        signal.addEventListener("abort", release);
        picker.addEventListener("change", () => {
            release();
            const file = picker.files[0];
            image.hidden = !file && !original;
            if (!image.hidden) image.src = file ? URL.createObjectURL(file) : original;
        }, { signal });
    }

    const error = postField?.querySelector(".form-row-errors");
    const min = element.hasAttribute("data-validate-length") ? element.minLength : 0;
    if (error) {
        const validate = () => {
            if (min) {
                const length = Array.from(element.value.trim()).length;
                const message = length < min ? `Для интро нужно минимум ${min} символов. Сейчас ${length}.` : "";
                element.setCustomValidity(message);
                if (message) error.textContent = message;
            }
            if (element.validity.valid) error.hidden = true;
        };
        validate();
        element.addEventListener("input", validate, { signal });
        element.addEventListener("invalid", (event) => {
            event.preventDefault();
            error.hidden = false;
            editor.codemirror.focus();
        }, { signal });
    }

    const detachUploads = attachUploads(element, fileInputEl, editor.codemirror);
    const detachMentions = postField && !postField.hasAttribute("data-no-mentions")
        ? attachMentions(element, editor.codemirror)
        : null;
    const cleanup = editor.cleanup.bind(editor);
    editor.cleanup = () => {
        listeners.abort();
        if (min) element.setCustomValidity("");
        clearTimeout(restore);
        detachMentions?.();
        detachUploads();
        cleanup();
    };

    // The browser can restore the textarea after CodeMirror initializes on back navigation.
    const restore = setTimeout(() => {
        if (element.value && !editor.codemirror.getValue()) {
            editor.codemirror.setValue(element.value);
        }
    }, 50);

    return editor;
}
