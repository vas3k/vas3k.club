import { useEffect, useState } from "react";
import ClubApi from "../lib/api.service";

const BOOKMARK_SYNC_EVENT = "club:bookmark";

export default function PostBookmark({ initialIsBookmarked = false, bookmarkUrl, className = "", removeOnly = false }) {
    const [active, setActive] = useState(initialIsBookmarked);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState("");

    useEffect(() => {
        if (!bookmarkUrl) return;
        const onSync = (event) => {
            if (event.detail?.bookmarkUrl !== bookmarkUrl) return;
            setActive(event.detail.active);
            setError("");
        };
        window.addEventListener(BOOKMARK_SYNC_EVENT, onSync);
        return () => window.removeEventListener(BOOKMARK_SYNC_EVENT, onSync);
    }, [bookmarkUrl]);

    async function toggle(event) {
        event.preventDefault();
        if (busy) return;
        const post = event.currentTarget.closest(".feed-post");
        setBusy(true);
        try {
            const data = await ClubApi[active ? "delete" : "post"](bookmarkUrl);
            setActive(data.is_bookmarked);
            setError("");
            if (bookmarkUrl) {
                window.dispatchEvent(new CustomEvent(BOOKMARK_SYNC_EVENT, {
                    detail: { bookmarkUrl, active: data.is_bookmarked },
                }));
            }
            if (removeOnly && !data.is_bookmarked) post?.setAttribute("hidden", "");
        } catch (failure) {
            setError(failure.message);
        } finally {
            setBusy(false);
        }
    }
    if (removeOnly) {
        return (
            <button
                type="button"
                className={`bookmark-remove ${className}`}
                onClick={toggle}
                disabled={busy}
                title={error || "Убрать из закладок"}
            >
                <i className="fas fa-times" />
            </button>
        );
    }

    const label = active ? "Убрать из закладок" : "В закладки";

    return (
        <a href={bookmarkUrl} className={className} onClick={toggle} title={error || label} aria-label={label}>
            {busy ? (
                "🤔"
            ) : (
                <>
                    <i className={active ? "fas fa-bookmark" : "far fa-bookmark"} />
                    <span className="post-action-label">&nbsp;{label}</span>
                </>
            )}
        </a>
    );
}
