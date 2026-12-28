import { act } from "react";
import { render } from "../../test/render";
import LinkPreview from "../components/LinkPreview";

it.each(["create", "edit"])("sends preview data and clears stale fields in %s mode", async mode => {
    vi.useFakeTimers();
    const input = document.createElement("input");
    const title = document.createElement("textarea");
    input.id = "url";
    title.id = "title";
    title.maxLength = 128;
    const form = document.createElement("form");
    form.append(input, title);
    document.body.append(form);
    const data = { title: "Video", description: "Summary", image: { url: "https://i.ytimg.com/test.jpg" } };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => data }));
    const view = render(LinkPreview, {
        inputId: input.id, titleId: title.id, mode, initialPreview: { title: "Restored" },
    });
    form.append(view.container);
    const paste = value => act(async () => {
        input.value = value;
        input.dispatchEvent(new Event("input"));
        await vi.advanceTimersByTimeAsync(500);
    });

    try {
        expect(view.container.textContent).toBe("Restored");
        expect(new FormData(form).get("preview_title")).toBe("Restored");

        for (const value of [
            "привет", "https://", "https://example", "https://example.", "ftp://example.org",
            "https://vas3k.club/post/1/", "http://127.0.0.1/test", "https://guest:pass@example.org",
            "https://example.org/?access_token=secret", "http://dev.local",
        ]) {
            await paste(value);
            expect(view.container.textContent).toBe("");
        }
        expect(fetch).not.toHaveBeenCalled();

        const url = "https://example.org/article?a=1&b=2";
        title.value = "Old title";
        await paste(url + "#private");
        expect(new URL(fetch.mock.calls[0][0]).searchParams.get("url")).toBe(url);
        expect(title.value).toBe(mode === "edit" ? "Old title" : "Video");
        expect(view.container.querySelector("img").src).toContain(encodeURIComponent(data.image.url));
        title.value = "My title";
        expect(Object.fromEntries(new FormData(form))).toEqual({
            preview_title: "Video", preview_description: "Summary", preview_image: data.image.url,
        });
        fetch.mockResolvedValueOnce({ ok: false });
        await paste("https://github.com/django/django");
        expect(view.container.querySelector('[role="status"]')).toBeTruthy();
        expect(title.value).toBe("My title");
        expect(new FormData(form).has("preview_image")).toBe(false);
        const slow = Promise.withResolvers();
        fetch.mockReturnValueOnce(slow.promise);
        await paste("https://example.org/slow");
        await paste("https://example.org/latest");
        await act(async () => {
            slow.resolve({ ok: true, json: async () => ({ title: "Stale" }) });
        });
        expect(new FormData(form).get("preview_title")).toBe("Video");
        await paste("");
        expect(view.container.textContent).toBe("");
    } finally {
        view.unmount();
        form.remove();
        vi.unstubAllGlobals();
        vi.useRealTimers();
    }
});
