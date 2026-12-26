import { act } from "react";
import { render } from "../../test/render";
import LinkPreview from "../components/LinkPreview";

it("previews arbitrary links, replaces the title and handles lookup failures", async () => {
    vi.useFakeTimers();
    const input = document.createElement("input");
    const title = document.createElement("textarea");
    input.id = "url";
    title.id = "title";
    title.maxLength = 128;
    document.body.append(input, title);
    const data = { title: "Video", image: { url: "https://i.ytimg.com/test.jpg" } };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => data }));
    const view = render(LinkPreview, { inputId: input.id, titleId: title.id });
    const paste = value => act(async () => {
        input.value = value;
        input.dispatchEvent(new Event("input"));
        await vi.advanceTimersByTimeAsync(500);
    });

    try {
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
        expect(title.value).toBe("Video");
        expect(view.container.querySelector("img").src).toContain(encodeURIComponent(data.image.url));
        title.value = "My title";
        fetch.mockResolvedValueOnce({ ok: false });
        await paste("https://github.com/django/django");
        expect(view.container.querySelector('[role="status"]')).toBeTruthy();
        expect(title.value).toBe("My title");
        await paste("");
        expect(view.container.textContent).toBe("");
    } finally {
        view.unmount();
        input.remove();
        title.remove();
        vi.unstubAllGlobals();
        vi.useRealTimers();
    }
});
