import { useEffect, useState } from "react";

const api = "https://api.linkmetadata.com/v1";

function previewUrl(value) {
    if (!/^https?:\/\//i.test(value) || !URL.canParse(value)) return;

    const url = new URL(value);
    const host = url.hostname.replace(/\.$/, "");
    if (url.username || url.password || host === location.hostname || !/\.[a-z][a-z0-9-]+$/i.test(host)) return;
    if (/(^|\.)vas3k\.club$|\.(local|internal|localhost|lan)$/i.test(host)) return;
    if ([...url.searchParams.keys()].some(key => /token|password|secret|signature|api[_-]?key|^code$/i.test(key))) return;

    url.hash = "";
    return api + "/metadata?url=" + encodeURIComponent(url.href);
}

export default function LinkPreview({ inputId, titleId, mode, initialPreview }) {
    const [preview, setPreview] = useState(initialPreview);

    useEffect(() => {
        const input = document.getElementById(inputId);
        const title = document.getElementById(titleId);
        let timer, controller, suggestion;

        function setTitle(value) {
            suggestion = value;
            title.value = value;
            title.dispatchEvent(new Event("input", { bubbles: true }));
        }

        function cancel() {
            clearTimeout(timer);
            controller?.abort();
        }

        function update() {
            cancel();
            setPreview(null);
            if (title.value === suggestion) setTitle("");

            const url = previewUrl(input.value.trim());
            if (!url) return;

            const previousTitle = title.value;
            controller = new AbortController();
            const { signal } = controller;

            timer = setTimeout(async () => {
                try {
                    const response = await fetch(url, {
                        signal: AbortSignal.any([signal, AbortSignal.timeout(6000)]),
                        referrerPolicy: "no-referrer",
                    });
                    if (!response.ok) throw new Error();
                    const { title: name, description, image } = await response.json();
                    if (signal.aborted) return;
                    const values = [name, description, image?.url].filter(Boolean);
                    if (!values.length || values.some(field => typeof field !== "string")) throw new Error();

                    setPreview({ title: name, description, image: image?.url?.replaceAll("&amp;", "&") });
                    if (name && title.value === previousTitle && (mode !== "edit" || !previousTitle)) {
                        setTitle(name.replace(/\s+/g, " ").trim().slice(0, title.maxLength));
                    }
                } catch {
                    if (!signal.aborted) setPreview({ error: true });
                }
            }, 350);
        }

        input.addEventListener("input", update);
        return () => {
            input.removeEventListener("input", update);
            cancel();
        };
    }, [inputId, titleId, mode]);

    if (!preview) return null;
    if (preview.error) return <p role="status">Не удалось загрузить превью. Ссылку всё равно можно опубликовать.</p>;

    const image = preview.image;
    return (
        <div className="link-preview">
            <input type="hidden" name="preview_title" value={preview.title || ""} />
            <input type="hidden" name="preview_description" value={preview.description || ""} />
            <input type="hidden" name="preview_image" value={image || ""} />
            {image && <img src={api + "/cors-proxy?url=" + encodeURIComponent(image)}
                alt="" referrerPolicy="no-referrer" onError={event => event.currentTarget.hidden = true} />}
            {preview.title && <strong>{preview.title}</strong>}
            {preview.description && <p>{preview.description}</p>}
        </div>
    );
}
