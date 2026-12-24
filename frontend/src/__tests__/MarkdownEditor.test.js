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
    delete Range.prototype.getBoundingClientRect;
    delete Range.prototype.getClientRects;
    delete Element.prototype.scrollIntoView;
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
});

function openPost() {
    document.body.innerHTML = '<form class="compose-form-text"><textarea name="text"></textarea></form>';
    editor = createFullMarkdownEditor(document.querySelector("textarea"));
    return editor.codemirror;
}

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
    await vi.waitFor(() => expect(editor.element.value).toBe(`!first\nsec${image}ond`));
    expect(cm.getCursor()).toMatchObject({ line: 0, ch: 1 });
});

it.each([false, true])("pastes the image without duplicating its URL (mobile %s)", async (mobile) => {
    vi.stubGlobal("matchMedia", () => ({ matches: mobile }));
    const cm = openPost();
    cm.focus();
    const paste = new Event("paste", { bubbles: true, cancelable: true });
    Object.defineProperty(paste, "clipboardData", { value: { files: [photo], getData: () => url } });
    cm.getInputField().dispatchEvent(paste);
    await vi.waitFor(() => expect(cm.getValue()).toBe(image));
    expect(fetch).toHaveBeenCalledTimes(1);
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

it("keeps the compact toolbar and synchronizes the underlying field outside post forms", () => {
    document.body.innerHTML = "<form><textarea></textarea></form>";
    const input = document.querySelector("textarea");
    const values = [];
    input.addEventListener("input", () => values.push(input.value));
    editor = createFullMarkdownEditor(input);
    expect(editor.gui.toolbar.querySelector(".editor-columns, .table")).toBeNull();
    expect(editor.gui.toolbar.querySelector(".upload-file")).not.toBeNull();
    editor.codemirror.setValue("updated");
    expect(values).toEqual(["updated"]);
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

    it("syncs the uploaded URL, cursor and draft, and submits once after switching replies", async () => {
        const input = reply("a");
        const cm = document.querySelector(".CodeMirror")?.CodeMirror;
        expect(Boolean(cm)).toBe(mode === "desktop");
        await act(async () => pickPhoto());
        expect(input.value).toBe(`@alice, ${image}`);
        expect(cm ? cm.getCursor().ch : input.selectionStart).toBe(input.value.length);
        expect(reply("b").value).toBe("");
        const restored = reply("a");
        expect(restored.value).toBe(input.value);
        const submit = vi.spyOn(restored.form, "requestSubmit").mockImplementation(() => {});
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

    it("keeps adjacent uploads in insertion order when the second finishes first", async () => {
        const input = reply("b");
        const first = Promise.withResolvers();
        fetch.mockReturnValueOnce(first.promise);
        await act(async () => {
            pickPhoto();
            pickPhoto();
        });
        expect(input.value.endsWith(image)).toBe(true);
        await act(async () => first.resolve(Response.json({ uploaded: "first.jpg" })));
        expect(input.value).toBe(`![](first.jpg)${image}`);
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
        expect(next.value).toBe(image);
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
