import { act } from "react";
import { render } from "../../test/render";
import ReplyForm from "../components/ReplyForm";
import { createFullMarkdownEditor } from "../lib/markdown-editor";

const photo = new File(["photo"], "pic.jpg", { type: "image/jpeg" });
const url = "https://i.vas3k.club/pic.jpg";
const image = `![](${url})`;
let view;
let editor;

beforeEach(() => {
    vi.stubGlobal("focus", vi.fn());
    // jsdom does not implement the native dialog methods.
    HTMLDialogElement.prototype.showModal = function () { this.open = true; };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
        this.dispatchEvent(new Event("close"));
    };
    vi.stubGlobal("matchMedia", () => ({ matches: false }));
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json({ uploaded: [url] })));
    Range.prototype.getBoundingClientRect = () => new DOMRect();
    Range.prototype.getClientRects = () => [];
    Element.prototype.scrollIntoView = vi.fn();
});

afterEach(() => {
    view?.unmount();
    editor?.cleanup();
    editor?.toTextArea();
    view = editor = null;
    document.body.replaceChildren();
    delete document.body.dataset.usersUrl;
    delete HTMLDialogElement.prototype.showModal;
    delete HTMLDialogElement.prototype.close;
    delete Range.prototype.getBoundingClientRect;
    delete Range.prototype.getClientRects;
    delete Element.prototype.scrollIntoView;
    vi.useRealTimers();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
});

function openPost() {
    document.body.innerHTML = '<form class="compose-form-text"><textarea name="text"></textarea></form>';
    editor = createFullMarkdownEditor(document.querySelector("textarea"));
    return editor.codemirror;
}

it("syncs the final Markdown once per multi-line operation", () => {
    const cm = openPost();
    cm.setValue("one\ntwo");
    const values = [];
    editor.element.addEventListener("input", () => values.push(editor.element.value));
    cm.operation(() => {
        cm.replaceRange("- ", { line: 0, ch: 0 });
        cm.replaceRange("- ", { line: 1, ch: 0 });
    });
    expect(values).toEqual(["- one\n- two"]);
});

it("keeps image previews across redraws and unrelated edits while images are loading", () => {
    const cm = openPost();
    cm.setValue([image, image, "text"].join("\n"));
    const previews = () => [0, 1].map(line => cm.lineInfo(line).widgets[0].node.querySelector("img"));
    const original = previews();
    expect(original.map(img => img.src)).toEqual([url, url]);
    cm.refresh();
    cm.replaceRange("!", { line: 2, ch: 4 });
    original[0].dispatchEvent(new Event("load"));
    original[1].dispatchEvent(new Event("error"));
    original.forEach((img, i) => expect(previews()[i]).toBe(img));
    expect(cm.getWrapperElement().querySelector("[data-img-src]")).toBeNull();
});

it.each([2, 3])("only shows one preview per image in %i columns", count => {
    const cm = openPost();
    const lines = ["{".repeat(count), image, image, "}".repeat(count)];
    cm.setValue([...lines, "```markdown", ...lines, "```"].join("\n"));
    const widgets = () => {
        const nodes = [];
        cm.eachLine(line => line.widgets?.forEach(widget => nodes.push(widget.node)));
        return nodes;
    };
    expect(widgets()).toHaveLength(1);
    expect(widgets()[0].classList.contains(`text-columns-${count}`)).toBe(true);
    expect(widgets()[0].querySelectorAll("img")).toHaveLength(2);
    cm.replaceRange("", { line: 3, ch: 0 }, { line: 3, ch: count });
    expect(widgets().map(node => node.className)).toEqual(["editor-image-preview", "editor-image-preview"]);
});

it("previews trailing images in quotes, spoilers, lists and line ends only", () => {
    const cm = openPost();
    const a = "https://i.vas3k.club/a.jpg";
    const b = "https://i.vas3k.club/b.jpg";
    cm.setValue([
        `![](${a})`,
        `![Подпись .image-wide](${b})`,
        `Вот фотка: ![](${a})   `,
        `Привет! Вот фото: ![](${b})`,
        `Текст до ![](${a}) текст после`,
        `![](${a}) ![](${b})`,
        `> ![](${a})`,
        `> Цитата ![](${b})`,
        `>! ![](${a})`,
        `- ![](${a})`,
        `1. Пункт ![](${b})`,
        `Текст | ![](${b})`,
        `| ![](${a}) | Подпись |`,
        `В коде: \`![](${a})\``,
        "```markdown",
        `![](${a})`,
        "```",
        `[ссылка](${a})`,
    ].join("\n"));

    const previewsByLine = [];
    cm.eachLine((line) => {
        const imgs = (line.widgets || []).flatMap(w => Array.from(w.node.querySelectorAll("img"), img => img.getAttribute("src")));
        if (imgs.length) previewsByLine.push([cm.getLineNumber(line), imgs]);
    });

    expect(previewsByLine).toEqual([
        [0, [a]],
        [1, [b]],
        [2, [a]],
        [3, [b]],
        [5, [b]],
        [6, [a]],
        [7, [b]],
        [8, [a]],
        [9, [a]],
        [10, [b]],
        [11, [b]],
    ]);
    expect(cm.lineInfo(0).widgets[0].node.querySelector("img").getAttribute("alt")).toBe("");
    expect(cm.lineInfo(1).widgets[0].node.querySelector("img").getAttribute("alt")).toBe("Подпись .image-wide");

    // Removing the opening code fence reveals the previously hidden preview below it.
    cm.replaceRange("", { line: 14, ch: 0 }, { line: 14, ch: 11 });
    expect(cm.lineInfo(15).widgets?.[0].node.querySelector("img")?.getAttribute("src")).toBe(a);

    // Typing an opening and closing code fence one character at a time toggles previews immediately.
    cm.setValue(`\n\n\n![](${a})`);
    expect(cm.lineInfo(3).widgets).toHaveLength(1);
    for (let ch = 0; ch < 3; ch++) cm.replaceRange("`", { line: 0, ch });
    expect(cm.lineInfo(3).widgets || []).toHaveLength(0);
    for (let ch = 0; ch < 3; ch++) cm.replaceRange("`", { line: 2, ch });
    expect(cm.lineInfo(3).widgets?.[0].node.querySelector("img")?.getAttribute("src")).toBe(a);
});

it("defers off-screen preview re-parsing until scrolled into view", () => {
    const cm = openPost();
    const lines = [
        "x~~~",
        image,
        ...Array.from({ length: 28 }, (_, i) => `Paragraph ${i}`),
        "{{",
        image,
        image,
        "}}",
        ...Array.from({ length: 20 }, (_, i) => `More ${i}`),
        image,
    ];
    cm.setValue(lines.join("\n"));

    let visibleBottom = 10;
    Object.defineProperty(cm.getWrapperElement(), "clientHeight", { configurable: true, value: 600 });
    vi.spyOn(cm, "getViewport").mockReturnValue({ from: 0, to: lines.length });
    vi.spyOn(cm, "lineAtHeight").mockImplementation(() => visibleBottom);
    const tokensSpy = vi.spyOn(cm, "getLineTokens");

    const colCloseLine = 33;
    const bottomImgLine = lines.length - 1;
    expect(cm.lineInfo(1).widgets).toHaveLength(1);
    expect(cm.lineInfo(colCloseLine).widgets?.[0].node.classList.contains("text-columns-2")).toBe(true);
    expect(cm.lineInfo(bottomImgLine).widgets).toHaveLength(1);

    // Ordinary edit at line 0 preserves the straddling column block (lines 30..33) without splitting it,
    // and does not re-parse the far off-screen image yet.
    cm.replaceRange("y", { line: 0, ch: 0 });
    expect(cm.lineInfo(1).widgets).toHaveLength(1);
    expect(cm.lineInfo(colCloseLine).widgets?.[0].node.classList.contains("text-columns-2")).toBe(true);
    expect(cm.lineInfo(31).widgets || []).toHaveLength(0);
    expect(tokensSpy).not.toHaveBeenCalledWith(bottomImgLine, true);

    // Turning line 0 into a fence hides visible previews immediately without re-parsing off-screen lines.
    cm.replaceRange("", { line: 0, ch: 0 }, { line: 0, ch: 2 });
    expect(cm.lineInfo(1).widgets || []).toHaveLength(0);
    expect(cm.lineInfo(bottomImgLine).widgets).toHaveLength(1);
    expect(tokensSpy).not.toHaveBeenCalledWith(bottomImgLine, true);

    // Scrolling down re-parses the off-screen images and clears their stale previews.
    visibleBottom = bottomImgLine;
    window.dispatchEvent(new Event("scroll"));
    expect(tokensSpy).toHaveBeenCalledWith(bottomImgLine, true);
    expect(cm.lineInfo(colCloseLine).widgets || []).toHaveLength(0);
    expect(cm.lineInfo(bottomImgLine).widgets || []).toHaveLength(0);
});

it.each([false, true])("completes a post mention at the cursor (mobile %s)", async (mobile) => {
    document.body.dataset.usersUrl = "/users.json";
    vi.stubGlobal("matchMedia", () => ({ matches: mobile }));
    fetch.mockResolvedValueOnce(Response.json({ users: [{ slug: "kate", full_name: "Екатерина" }] }));
    const cm = openPost();
    cm.setValue("Привет мир");
    cm.setCursor(0, 7);
    cm.replaceSelection("@Ек");
    const option = await vi.waitFor(() => {
        const item = document.querySelector(".mention-autocomplete-hint__option");
        expect(item?.textContent).toBe("Екатерина @kate");
        return item;
    });
    expect(fetch).toHaveBeenCalledWith("/search/users.json?q=" + encodeURIComponent("Ек"), expect.anything());
    vi.useFakeTimers();
    if (mobile) option.click();
    else cm.getInputField().dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
    expect(cm.getValue()).toBe("Привет @kate мир");
    expect(editor.element.value).toBe(cm.getValue());
    expect(cm.getCursor().ch).toBe(13);
    await vi.advanceTimersByTimeAsync(300);
    expect(cm.getAllMarks()).toHaveLength(mobile ? 0 : 1);
    expect(fetch).toHaveBeenCalledOnce();
    expect(document.querySelector(".mention-autocomplete-hint")).toBeNull();
});

it("previews desktop mentions without changing Markdown or hiding code", async () => {
    document.body.dataset.usersUrl = "/users.json";
    fetch.mockResolvedValueOnce(Response.json({ users: [{ slug: "alex", full_name: "Alex Doe", avatar: "/a.png" }] }));
    const cm = openPost();
    const text = "@alex, привет @alex и @unknown\n\n` @alex`\n\n```\n@alex\n```";
    cm.setValue(text);
    cm.execCommand("goDocEnd");
    await vi.waitFor(() => expect(cm.getAllMarks()).toHaveLength(2));
    const [first, second] = cm.getAllMarks().map(mark => mark.replacedWith);
    expect(first.textContent).toBe("@Alex Doe");
    expect(second.querySelector("img").getAttribute("src")).toBe("/a.png");
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(fetch.mock.calls[0][1].body).toBe("slugs=alex&slugs=unknown");
    expect(editor.element.value).toBe(text);
    first.click();
    expect(cm.getCursor().ch).toBe(5);
    expect(cm.getAllMarks()).toHaveLength(1);
    cm.replaceSelection("a");
    expect(cm.getValue()).toBe(text.replace("@alex", "@alexa"));
});

it("restores mentions after editing and skips rescans when navigating ordinary paragraphs", async () => {
    vi.useFakeTimers();
    document.body.dataset.usersUrl = "/users.json";
    fetch.mockResolvedValueOnce(Response.json({ users: [{ slug: "vera", full_name: "Вера" }] }));
    const cm = openPost();
    cm.setValue("@vera, привет!\nВторой абзац.");
    cm.execCommand("goDocEnd");
    await vi.advanceTimersByTimeAsync(300);
    expect(cm.getAllMarks()[0].replacedWith.textContent).toBe("@Вера");

    cm.setCursor(0, 3);
    await vi.advanceTimersByTimeAsync(300);
    expect(cm.getAllMarks()).toHaveLength(0);
    cm.setCursor(1, 0);
    await vi.advanceTimersByTimeAsync(300);
    expect(cm.getAllMarks()).toHaveLength(1);
    expect(fetch).toHaveBeenCalledOnce();

    const scan = vi.spyOn(cm, "getAllMarks");
    cm.setCursor(1, 5);
    await vi.advanceTimersByTimeAsync(300);
    expect(scan).not.toHaveBeenCalled();
});

it("ignores a late profile response after editing the slug", async () => {
    document.body.dataset.usersUrl = "/users.json";
    let resolve;
    fetch.mockReturnValueOnce(new Promise(done => { resolve = done; }));
    const cm = openPost();
    cm.setValue("@before ");
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledOnce());
    vi.useFakeTimers();
    cm.setValue("Исправлено");
    resolve(Response.json({ users: [{ slug: "before", full_name: "Before" }] }));
    await vi.advanceTimersByTimeAsync(300);
    expect(cm.getAllMarks()).toHaveLength(0);
    expect(editor.element.value).toBe("Исправлено");
});

it("dismisses post suggestions when moving away from a mention", async () => {
    fetch.mockResolvedValueOnce(Response.json({ users: [{ slug: "kate", full_name: "Kate" }] }));
    const cm = openPost();
    cm.replaceSelection("@ka");
    await vi.waitFor(() => expect(document.querySelector(".mention-autocomplete-hint")).not.toBeNull());
    cm.setCursor(0, 0);
    expect(document.querySelector(".mention-autocomplete-hint")).toBeNull();
});

it("drops a photo at the pointer and keeps subsequent edits and cursor movement", async () => {
    const cm = openPost();
    cm.setValue("first\nsecond");
    cm.setSelection({ line: 0, ch: 1 }, { line: 0, ch: 4 });
    vi.spyOn(cm, "coordsChar").mockReturnValue({ line: 1, ch: 3 });
    const drop = new MouseEvent("drop", { clientX: 42, clientY: 75, bubbles: true, cancelable: true });
    Object.defineProperty(drop, "dataTransfer", { value: { files: [photo] } });
    cm.getScrollerElement().dispatchEvent(drop);
    expect(cm.coordsChar).toHaveBeenCalledWith({ left: 42, top: 75 }, "window");
    expect(drop.defaultPrevented).toBe(true);
    cm.setCursor(0, 0);
    cm.replaceSelection("!");
    await vi.waitFor(() => expect(editor.element.value).toBe(`!first\nsec${image}\nond`));
    expect(cm.getCursor()).toMatchObject({ line: 0, ch: 1 });
});

it.each([false, true])("pastes the image without duplicating its URL (mobile %s)", async (mobile) => {
    vi.stubGlobal("matchMedia", () => ({ matches: mobile }));
    const cm = openPost();
    cm.focus();
    const paste = new Event("paste", { bubbles: true, cancelable: true });
    Object.defineProperty(paste, "clipboardData", { value: { files: [photo], getData: () => url } });
    cm.getInputField().dispatchEvent(paste);
    await vi.waitFor(() => expect(cm.getValue()).toBe(`${image}\n`));
    if (!mobile) expect(cm.getCursor()).toMatchObject({ line: 1, ch: 0 });
    expect(fetch).toHaveBeenCalledTimes(1);
});

it.each([
    ["> ", `> ${image}\n> `, { line: 1, ch: 2 }],
    [">! ", `>! ${image}\n>! `, { line: 1, ch: 3 }],
    ["- ", `- ${image}\n- `, { line: 1, ch: 2 }],
    ["1. ", `1. ${image}\n2. `, { line: 1, ch: 3 }],
])("continues markdown block prefix on upload after %j", async (prefix, expected, cursor) => {
    const cm = openPost();
    cm.setValue(prefix);
    cm.setCursor(0, prefix.length);
    cm.focus();
    const paste = new Event("paste", { bubbles: true, cancelable: true });
    Object.defineProperty(paste, "clipboardData", { value: { files: [photo] } });
    cm.getInputField().dispatchEvent(paste);
    await vi.waitFor(() => expect(cm.getValue()).toBe(expected));
    expect(cm.getCursor()).toMatchObject(cursor);
});

it("does not insert a newline when uploading inside a table row", async () => {
    const cm = openPost();
    cm.setValue("|  | Подпись |");
    cm.setCursor(0, 2);
    cm.focus();
    const paste = new Event("paste", { bubbles: true, cancelable: true });
    Object.defineProperty(paste, "clipboardData", { value: { files: [photo] } });
    cm.getInputField().dispatchEvent(paste);
    await vi.waitFor(() => expect(cm.getValue()).toBe(`| ${image} | Подпись |`));
    expect(cm.getCursor()).toMatchObject({ line: 0, ch: 2 + image.length });
});

it("leaves text-only paste to CodeMirror", () => {
    const cm = openPost();
    cm.focus();
    const paste = new Event("paste", { bubbles: true, cancelable: true });
    Object.defineProperty(paste, "clipboardData", { value: { files: [], getData: () => url } });
    cm.getInputField().dispatchEvent(paste);
    expect(cm.getValue()).toBe(url);
    expect(fetch).not.toHaveBeenCalled();
});

it("starts a block spoiler, continues it on Enter and exits on an empty line", () => {
    const cm = openPost();
    editor.gui.toolbar.querySelector(".spoiler").click();
    expect(cm.getValue()).toBe(">! ");
    cm.replaceSelection("one");
    press(cm, "Enter");
    expect(cm.getValue()).toBe(">! one\n>! ");
    cm.replaceSelection("two");
    press(cm, "Enter");
    press(cm, "Enter");
    cm.replaceSelection("end");
    expect(cm.getValue()).toBe(">! one\n>! two\n\nend");
});

function press(cm, key, shiftKey = false) {
    const keyCode = key === "Enter" ? 13 : 9;
    cm.triggerOnKeyDown(new KeyboardEvent("keydown", { key, keyCode, shiftKey }));
}

function editorAtEnd(source) {
    const cm = openPost();
    cm.setValue(source);
    cm.execCommand("goDocEnd");
    return cm;
}

it.each([
    ["> quote", "> "],
    ["> > nested", "> > "],
    ["  >! secret", "  >! "],
    [">!inline!<", ""],
    ["> quote >!inline!<", "> "],
    ["> >!inline!<", "> "],
    ["- one", "- "],
    ["1. one", "2. "],
    ["- [x] done", "- [ ] "],
    ["- parent\n\t- child", "\t- "],
    ["> - one", "> - "],
    ["> 9. nine", "> 10. "],
    [">! - one", ">! - "],
    [">! > - [x] done", ">! > - [ ] "],
    [">! 1. parent\n>!     1. child", ">!     2. "],
    ["- > quote", "  > "],
    ["~~~\n>! code", ""],
    ["~~~\n1. code", ""],
])("handles Enter after %s", (source, next) => {
    const cm = editorAtEnd(source);
    press(cm, "Enter");
    expect(cm.getValue()).toBe(source + "\n" + next);
});

it.each([
    ["> > ", "> "],
    ["> - ", "> "],
    [">! 2. ", ">! "],
    ["- parent\n\t- ", "- parent\n- "],
    ["1. parent\n\t2. ", "1. parent\n2. "],
    [">! - parent\n>!     - ", ">! - parent\n>! - "],
    ["- one\n- ", "- one\n\n"],
])("exits one level on an empty marker in %s", (source, expected) => {
    const cm = editorAtEnd(source);
    press(cm, "Enter");
    expect(cm.getValue()).toBe(expected);
});

it.each([
    ["- a", "- a"],
    ["> - a", "> - a"],
    ["- a\n- b", "- a\n\t- b"],
    ["1. a\n2. b", "1. a\n\t1. b"],
    ["1. a\n\t1. b\n2. c", "1. a\n\t1. b\n\t2. c"],
    ["> a", "> > a"],
    [">! a", ">! > a"],
    [">!inline!<", ">!inline!<"],
    ["> - a\n> - b", "> - a\n>     - b"],
    [">! 1. a\n>! 2. b", ">! 1. a\n>!     1. b"],
    ["~~~\n> code", "~~~\n\t> code"],
])("indents and unindents %s", (source, expected) => {
    const cm = editorAtEnd(source);
    press(cm, "Tab");
    expect(cm.getValue()).toBe(expected);
    press(cm, "Tab", true);
    expect(cm.getValue()).toBe(source);
});

it.each([
    ["- a\n- b\n- c", "- a\n\t- b\n\t- c"],
    ["1. a\n2. b\n3. c", "1. a\n\t1. b\n\t2. c"],
    ["> a\n> b\n> c", "> a\n> > b\n> > c"],
])("indents selected lines together in %s", (source, expected) => {
    const cm = editorAtEnd(source);
    cm.setSelection({ line: 1, ch: 0 }, cm.getCursor());
    press(cm, "Tab");
    expect(cm.getValue()).toBe(expected);
    press(cm, "Tab", true);
    expect(cm.getValue()).toBe(source);
});

it.each(["1. one", "> quote", ">! - hidden"])("inserts a plain newline with Shift-Enter after %s", (source) => {
    const cm = editorAtEnd(source);
    press(cm, "Enter", true);
    expect(cm.getValue()).toBe(source + "\n");
});

it("starts a nested numbered list, continues it and returns to the parent number", () => {
    const cm = editorAtEnd("1. parent");
    press(cm, "Enter");
    press(cm, "Tab");
    cm.replaceSelection("child");
    press(cm, "Enter");
    expect(cm.getValue()).toBe("1. parent\n\t1. child\n\t2. ");
    press(cm, "Enter");
    cm.replaceSelection("next");
    expect(cm.getValue()).toBe("1. parent\n\t1. child\n2. next");
});

it("leaves a list inside a spoiler one level at a time", () => {
    const cm = editorAtEnd(">! - item");
    press(cm, "Enter");
    press(cm, "Enter");
    expect(cm.getValue()).toBe(">! - item\n>! ");
    press(cm, "Enter");
    cm.replaceSelection("outside");
    expect(cm.getValue()).toBe(">! - item\n\noutside");
});

it("separates a block spoiler from the text on both sides of the cursor", () => {
    const cm = openPost();
    cm.setValue("beforeafter");
    cm.setCursor(0, 6);
    editor.gui.toolbar.querySelector(".spoiler").click();
    cm.replaceSelection("secret");
    expect(cm.getValue()).toBe("before\n\n>! secret\n\nafter");
});

it("keeps adjacent paragraphs outside a spoiler inserted on a blank line", () => {
    const cm = openPost();
    cm.setValue("before\n\nafter");
    cm.setCursor(1, 0);
    editor.gui.toolbar.querySelector(".spoiler").click();
    cm.replaceSelection("secret");
    expect(cm.getValue()).toBe("before\n\n>! secret\n\nafter");
});

it("wraps selected lines in inline spoilers without a prompt", () => {
    const cm = openPost();
    const button = editor.gui.toolbar.querySelector(".spoiler");
    const prompt = vi.spyOn(window, "prompt");
    cm.setValue("one\n\ntwo");
    cm.execCommand("selectAll");
    button.click();
    expect(cm.getValue()).toBe(">!one!<\n\n>!two!<");
    expect(prompt).not.toHaveBeenCalled();
});

it("wraps selected lines in post columns and inserts the requested table size", () => {
    const cm = openPost();
    cm.setValue("one\ntwo");
    cm.execCommand("selectAll");
    editor.gui.toolbar.querySelector(".columns-2").click();
    expect(cm.getValue()).toBe("{{\none\ntwo\n}}");
    cm.execCommand("goDocEnd");
    vi.spyOn(window, "prompt").mockReturnValue("2 × 3");
    editor.gui.toolbar.querySelector(".table").click();
    expect(cm.getValue()).toContain("| Колонка 1 | Колонка 2 |");
    expect(cm.getValue().match(/Текст/g)).toHaveLength(6);
});

it("syncs the onboarding editor with the counter and form without looking up members", async () => {
    vi.useFakeTimers();
    document.body.innerHTML = '<form class="compose-form-text" data-no-mentions><textarea name="intro" minlength="600" data-counter></textarea></form>';
    const input = document.querySelector("textarea");
    editor = createFullMarkdownEditor(input);
    expect(editor.gui.toolbar.querySelector(".columns-2")).not.toBeNull();
    act(() => editor.codemirror.setValue("@anna"));
    await vi.advanceTimersByTimeAsync(400);
    expect(fetch).not.toHaveBeenCalled();
    expect(document.querySelector(".markdown-counter.bad").textContent).toBe("💩 5 / 600");
    const text = "**Intro** ".repeat(60);
    act(() => editor.codemirror.setValue(text));
    expect(document.querySelector(".markdown-counter.good").textContent).toBe("🙂 600");
    expect(new FormData(input.form).get("intro")).toBe(text);
});

it.each(["intro", "text"])("blocks short Markdown in the %s intro field", name => {
    document.body.innerHTML = `<form><div class="compose-form-text">
        <textarea name="${name}" minlength="600" data-validate-length required>Короткое интро</textarea>
        <div class="form-row-errors" hidden></div>
    </div></form>`;
    const input = document.querySelector("textarea");
    editor = createFullMarkdownEditor(input);
    const submit = vi.fn(event => event.preventDefault());
    input.form.addEventListener("submit", submit);
    input.form.requestSubmit();
    const error = document.querySelector(".form-row-errors");
    expect(error.hidden).toBe(false);
    expect(error.textContent).toContain("600");
    const short = "я".repeat(598) + "😎";
    editor.codemirror.setValue("  " + short + "  ");
    input.form.requestSubmit();
    expect(submit).not.toHaveBeenCalled();
    expect(error.textContent).toContain("599");
    editor.codemirror.setValue(short + "!");
    expect(error.hidden).toBe(true);
    input.form.requestSubmit();
    expect(submit).toHaveBeenCalledOnce();
});

it("counts project drafts against the publication limit without enforcing it", () => {
    document.body.innerHTML = '<textarea data-counter="1500" data-counter-label="Для публикации ">Draft</textarea>';
    const input = document.querySelector("textarea");
    editor = createFullMarkdownEditor(input);
    const counter = document.querySelector(".markdown-counter");
    expect(counter.textContent).toBe("Для публикации 💩 5 / 1500");
    expect(input.checkValidity()).toBe(true);
    for (const [count, emoji] of [[1500, "🙂"], [1600, "😎"], [1800, "🚀"], [2000, "💎🚀👍"]]) {
        editor.codemirror.setValue("x".repeat(count));
        expect(counter.textContent).toBe("Для публикации " + emoji + " " + count);
    }
});

it("shares the main toolbar without Club-only formatting outside post forms", () => {
    document.body.innerHTML = "<form><textarea></textarea></form>";
    const input = document.querySelector("textarea");
    const values = [];
    input.addEventListener("input", () => values.push(input.value));
    editor = createFullMarkdownEditor(input);
    expect(document.querySelector(".markdown-counter")).toBeNull();
    expect(editor.gui.toolbar.querySelector(".columns-2, .table, .spoiler")).toBeNull();
    expect(editor.gui.toolbar.querySelector(".image")).not.toBeNull();
    expect(editor.gui.toolbar.querySelector(".strikethrough")).not.toBeNull();
    editor.codemirror.setValue("updated");
    expect(values).toEqual(["updated"]);
});

async function addLink(button, expectedLabel) {
    await act(async () => button.click());
    const dialog = document.querySelector(".markdown-link-dialog");
    const form = dialog.querySelector("form");
    expect(form.elements.label.value).toBe(expectedLabel);
    form.elements.href.value = "https://example.org/a(b)";
    act(() => form.requestSubmit());
    expect(dialog.isConnected).toBe(false);
}

it("uses the link dialog in the post toolbar and escapes Markdown delimiters", async () => {
    const cm = openPost();
    cm.setValue("text [1]");
    cm.execCommand("selectAll");
    await addLink(editor.gui.toolbar.querySelector(".fa-link"), "text [1]");
    expect(cm.getValue()).toBe("[text \\[1\\]](https://example.org/a\\(b\\))");
});

it("combines independent button styles with selected text in posts", async () => {
    const cm = openPost();
    cm.setValue("Читать");
    cm.execCommand("selectAll");
    const button = editor.gui.toolbar.querySelector(".fa-button");
    expect(button.closest("button").nextElementSibling.querySelector(".fa-eye-slash")).not.toBeNull();
    await act(async () => button.click());
    const form = document.querySelector(".markdown-link-dialog form");
    for (const option of ["Синий", "L", "Красный"]) {
        act(() => form.querySelector('[aria-label="' + option + '"]').click());
    }
    expect(form.querySelector(".markdown-button-preview .button-red.button-big").textContent).toBe("Читать");
    form.elements.href.value = "https://example.org";
    act(() => form.requestSubmit());
    expect(cm.getValue()).toBe("[.button.button-red.button-big Читать](https://example.org)");
});

function reply(id) {
    act(() => document.querySelector(`[data-reply-to="${id}"]`).click());
    return document.querySelector("textarea[name=text]");
}

function pickPhoto() {
    const picker = document.querySelector("input[type=file]");
    Object.defineProperty(picker, "files", { configurable: true, value: [photo] });
    picker.dispatchEvent(new Event("change"));
}

describe.each(["mobile", "desktop"])("%s replies", (mode) => {
    beforeEach(() => {
        vi.stubGlobal("matchMedia", () => ({ matches: mode === "mobile" }));
        document.body.innerHTML = `
            <div id="comment-a"><button data-reply-to="a" data-reply-username="alice"></button></div>
            <div id="comment-b"><button data-reply-to="b"></button></div>`;
        view = render(ReplyForm);
    });

    it("inserts links at the caret, wraps selections and keeps the draft", async () => {
        const input = reply("b");
        const cm = document.querySelector(".CodeMirror")?.CodeMirror;
        const link = document.querySelector('[title="Вставить ссылку"]');
        const submit = vi.fn(event => event.preventDefault());
        input.form.addEventListener("submit", submit);
        await addLink(link, "");
        expect(cm ? cm.getCursor().ch : input.selectionStart).toBe(1);
        expect(input.value).toBe("[](https://example.org/a\\(b\\))");
        if (cm) {
            cm.setValue("one two");
            cm.setSelection({ line: 0, ch: 4 }, { line: 0, ch: 7 });
        } else {
            input.value = "one two";
            input.setSelectionRange(4, 7);
        }
        await addLink(link, "two");
        expect(input.value).toBe("one [two](https://example.org/a\\(b\\))");
        expect(submit).not.toHaveBeenCalled();
        reply("a");
        expect(reply("b").value).toBe(input.value);
    });

    it("follows the caret when an upload finishes inside the link dialog", async () => {
        const input = reply("b");
        const pending = Promise.withResolvers();
        fetch.mockReturnValueOnce(pending.promise);
        act(() => pickPhoto());
        await act(async () => document.querySelector('[title="Вставить ссылку"]').click());
        await act(async () => pending.resolve(Response.json({ uploaded: [url] })));
        const form = document.querySelector(".markdown-link-dialog form");
        form.elements.href.value = "/post/33531/";
        expect(form.checkValidity()).toBe(false);
        form.elements.href.value = "https://vas3k.club/post/33531/";
        act(() => form.requestSubmit());
        expect(input.value).toBe(image + "\n[](https://vas3k.club/post/33531/)");
    });

    it("opens the same dialog on Ctrl+K and cancels without editing", async () => {
        const input = reply("a");
        const cm = document.querySelector(".CodeMirror")?.CodeMirror;
        const target = cm?.getInputField() || input;
        await act(async () => target.dispatchEvent(new KeyboardEvent("keydown", {
            key: "k", keyCode: 75, ctrlKey: true, bubbles: true, cancelable: true,
        })));
        const dialog = document.querySelector(".markdown-link-dialog");
        expect(dialog.open).toBe(true);
        act(() => dialog.querySelector('button[aria-label="Закрыть"]').click());
        expect(input.value).toBe("@alice, ");
        expect(document.activeElement).toBe(target);
    });

    it("places the caret after the default button prefix in replies", async () => {
        vi.stubGlobal("ResizeObserver", class { observe() { } unobserve() { } disconnect() { } });
        const input = reply("b");
        const cm = document.querySelector(".CodeMirror")?.CodeMirror;
        await act(async () => document.querySelector('[title="Стили"]').click());
        await addLink(document.querySelector(".comment-styles .fa-button").closest("button"), "");
        expect(input.value).toBe("[.button ](https://example.org/a\\(b\\))");
        expect(cm ? cm.getCursor().ch : input.selectionStart).toBe("[.button ".length);
    });

    it("formats a multiline reply from the compact menu", async () => {
        vi.stubGlobal("ResizeObserver", class { observe() { } unobserve() { } disconnect() { } });
        const input = reply("b");
        const cm = document.querySelector(".CodeMirror")?.CodeMirror;
        if (cm) {
            cm.setValue("one\ntwo");
            cm.execCommand("selectAll");
        } else {
            input.value = "one\ntwo";
            input.select();
        }
        expect(document.querySelectorAll(".comment-tools button")).toHaveLength(3);
        await act(async () => document.querySelector('[title="Стили"]').click());
        const styles = [...document.querySelectorAll(".comment-styles button")];
        expect(styles.map(button => button.textContent.trim())).toEqual([
            "Жирный", "Курсив", "Зачёркнутый", "Цитата", "Код", "Список", "Кнопка", "Спойлер",
        ]);
        await act(async () => styles[3].click());
        expect(input.value).toBe("> one\n> two");
        expect(document.querySelector(".comment-styles")).toBeNull();
    });

    it("immediately previews the reply recipient only in desktop CodeMirror", () => {
        document.body.dataset.usersUrl = "/users.json";
        document.body.insertAdjacentHTML("beforeend",
            '<a class="comment-header-author-name" data-author-slug="alice">Alice</a>');
        const input = reply("a");
        const cm = document.querySelector(".CodeMirror")?.CodeMirror;
        if (mode === "desktop") expect(cm.getAllMarks()[0]?.replacedWith.textContent).toBe("@Alice");
        else expect(document.querySelector(".user-mention")).toBeNull();
        expect(input.value).toBe("@alice, ");
        expect(fetch).not.toHaveBeenCalled();
    });

    it("syncs the uploaded URL, cursor and draft, and submits once after switching replies", async () => {
        const input = reply("a");
        const cm = document.querySelector(".CodeMirror")?.CodeMirror;
        expect(Boolean(cm)).toBe(mode === "desktop");
        await act(async () => pickPhoto());
        expect(input.value).toBe(`@alice, ${image}\n`);
        if (cm) {
            expect(cm.getCursor()).toMatchObject({ line: 1, ch: 0 });
        } else {
            expect(input.selectionStart).toBe(input.value.length);
        }
        expect(reply("b").value).toBe("");
        const restored = reply("a");
        expect(restored.value).toBe(input.value);
        const submit = vi.spyOn(restored.form, "requestSubmit").mockImplementation(() => { });
        const target = document.querySelector(".CodeMirror")?.CodeMirror.getInputField() || restored;
        target.dispatchEvent(
            new KeyboardEvent("keydown", { key: "Enter", ctrlKey: true, bubbles: true, cancelable: true }),
        );
        expect(submit).toHaveBeenCalledTimes(1);
    });

    it("completes a local mention and saves the result in the draft", () => {
        document.body.insertAdjacentHTML(
            "beforeend",
            '<a class="comment-header-author-name" data-author-slug="alice">Alice</a>',
        );
        const input = reply("b");
        const cm = document.querySelector(".CodeMirror")?.CodeMirror;
        act(() => {
            if (cm) cm.replaceSelection("@al");
            else {
                input.value = "@al";
                input.dispatchEvent(new Event("input"));
            }
        });
        act(() => document.querySelector(".mention-autocomplete-hint__option").click());
        expect(input.value).toBe("@alice ");
        reply("a");
        expect(reply("b").value).toBe("@alice ");
    });

    it("keeps local name prefixes and merges matching members without duplicates", async () => {
        document.body.insertAdjacentHTML(
            "beforeend",
            '<a class="comment-header-author-name" data-author-slug="kat">Katerina</a>' +
            '<a class="comment-header-author-name" data-author-slug="kay">Kay</a>',
        );
        const input = reply("b");
        const cm = document.querySelector(".CodeMirror")?.CodeMirror;
        fetch.mockResolvedValueOnce(Response.json({
            users: [
                { slug: "ka", full_name: "Kate" },
                { slug: "kat", full_name: "Katerina" },
            ]
        }));
        act(() => {
            if (cm) cm.replaceSelection("@Ka");
            else {
                input.value = "@Ka";
                input.dispatchEvent(new Event("input"));
            }
        });
        const options = () => document.querySelectorAll(".mention-autocomplete-hint__option");
        expect(options()[0].textContent).toContain("@kat");
        const target = cm?.getInputField() || input;
        const press = (key) => act(() => target.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true })));
        press("ArrowDown");
        await act(async () => vi.waitFor(() => expect(fetch).toHaveBeenCalled()));
        expect(options()).toHaveLength(3);
        expect(options()[0].textContent).toContain("Kate @ka");
        press("Enter");
        expect(input.value).toBe("@kay ");
    });

    it("keeps adjacent uploads in insertion order when the second finishes first", async () => {
        const input = reply("b");
        const first = Promise.withResolvers();
        fetch.mockReturnValueOnce(first.promise);
        await act(async () => {
            pickPhoto();
            pickPhoto();
        });
        expect(input.value.endsWith(`${image}\n`)).toBe(true);
        await act(async () => first.resolve(Response.json({ uploaded: "first.jpg" })));
        expect(input.value).toBe(`![](first.jpg)\n${image}\n`);
    });

    it("does not restore a placeholder deleted while uploading", async () => {
        const input = reply("b");
        await act(async () => {
            pickPhoto();
            const cm = document.querySelector(".CodeMirror")?.CodeMirror;
            if (cm) cm.setValue("edited");
            else {
                input.value = "edited";
                input.dispatchEvent(new Event("input"));
            }
        });
        expect(input.value).toBe("edited");
    });

    it("ignores an upload that finishes after switching to another reply", async () => {
        reply("a");
        const pending = Promise.withResolvers();
        fetch.mockReturnValueOnce(pending.promise);
        act(() => pickPhoto());
        const next = reply("b");
        await act(async () => pending.resolve(Response.json({ uploaded: [url] })));
        expect(next.value).toBe("");
        await act(async () => pickPhoto());
        expect(next.value).toBe(`${image}\n`);
        expect(fetch).toHaveBeenCalledTimes(2);
        expect(reply("a").value).toBe("@alice, ");
    });

    it("shows an upload failure for an empty URL list", async () => {
        const input = reply("b");
        fetch.mockResolvedValueOnce(Response.json({ uploaded: [] }));
        await act(async () => pickPhoto());
        expect(input.value).toContain("Ошибка при загрузке");
    });
});

it("keeps the article title on one logical line and enters the Markdown source", () => {
    document.body.innerHTML = `
        <form class="article-sheet">
            <label class="article-heading">
                <span class="article-title-prefix"><span>Проект:</span></span><textarea class="article-title" name="title" placeholder="Пример"></textarea>
            </label>
            <div class="compose-form-text">
                <textarea name="text">## Intro</textarea>
            </div>
        </form>`;
    editor = createFullMarkdownEditor(document.querySelector('[name="text"]'));
    const title = document.querySelector(".article-title");
    const focus = vi.spyOn(editor.codemirror, "focus");
    expect(title.previousElementSibling.textContent).toBe("Проект:");
    title.value = "First\nsecond";
    title.dispatchEvent(new Event("input"));
    expect(title.value).toBe("First second");
    expect(new FormData(title.form).get("title")).toBe("First second");
    title.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", isComposing: true }));
    expect(focus).not.toHaveBeenCalled();
    title.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" }));
    expect(focus).toHaveBeenCalledOnce();
});

it("releases the project cover when the editor closes", () => {
    document.body.innerHTML = `
        <form class="article-sheet">
            <label class="article-image"><img hidden><input type="file"></label>
            <div class="compose-form-text"><textarea name="text"></textarea></div>
        </form>`;
    const revokeObjectURL = vi.fn();
    vi.stubGlobal("URL", class extends URL {
        static createObjectURL = () => "blob:cover";
        static revokeObjectURL = revokeObjectURL;
    });
    editor = createFullMarkdownEditor(document.querySelector("textarea"));
    const picker = document.querySelector("input[type=file]");
    Object.defineProperty(picker, "files", { value: [photo] });
    picker.dispatchEvent(new Event("change"));
    expect(document.querySelector(".article-image img").src).toBe("blob:cover");
    editor.cleanup();
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:cover");
    editor.toTextArea();
    editor = null;
});

it("initializes the Markdown body without a title in intros and battles", () => {
    document.body.innerHTML = `
        <form class="article-sheet">
            <div class="compose-form-text">
                <textarea name="text"></textarea>
            </div>
        </form>`;
    editor = createFullMarkdownEditor(document.querySelector("textarea"));
    expect(editor.codemirror.getValue()).toBe("");
});

it("keeps the thread reply template separate from the main editor", () => {
    document.body.innerHTML = `
        <form>
            <div class="article-sheet">
                <textarea class="article-title"></textarea>
                <div class="compose-form-text"><textarea name="text"></textarea></div>
            </div>
            <section class="compose-form-comment-template compose-form-text">
                <textarea name="comment_template" required></textarea>
                <div class="form-row-errors" hidden></div>
            </section>
        </form>`;
    editor = createFullMarkdownEditor(document.querySelector('[name="text"]'));
    const reply = createFullMarkdownEditor(document.querySelector('[name="comment_template"]'));
    try {
        expect(editor.gui.toolbar).toBeTruthy();
        expect(document.querySelector(".compose-form-comment-template .editor-toolbar")).toBeNull();
        const focus = vi.spyOn(reply.codemirror, "focus");
        document.querySelector(".article-title").dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" }));
        expect(focus).not.toHaveBeenCalled();
        const error = document.querySelector(".form-row-errors");
        expect(reply.element.checkValidity()).toBe(false);
        expect(error.hidden).toBe(false);
        expect(focus).toHaveBeenCalledOnce();
        reply.codemirror.setValue("**Мой ответ**");
        expect(error.hidden).toBe(true);
        expect(reply.element.checkValidity()).toBe(true);
        expect(editor.element.value).toBe("");
    } finally {
        reply.cleanup();
        reply.toTextArea();
    }
});
