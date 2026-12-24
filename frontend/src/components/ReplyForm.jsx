import { useEffect, useRef, useState } from "react";
import { createPortal, flushSync } from "react-dom";
import App from "../App";
import { mountIslands } from "../core/islands";
import ClubApi from "../lib/api.service";
import MarkdownEditor from "./MarkdownEditor";

export default function ReplyForm({ avatarUrl, username, createReplyUrl }) {
    const [reply, setReply] = useState(null);
    const [isSending, setIsSending] = useState(false);
    const [errors, setErrors] = useState({});
    const drafts = useRef({});
    const target = useRef(null);
    const sequence = useRef(0);

    useEffect(() => {
        const container = document.createElement("div");
        container.className = "reply-form-container";
        target.current = container;
        const open = (event) => {
            const button = event.target.closest("[data-reply-to]");
            if (!button) return;
            const comment = document.getElementById(`comment-${button.dataset.replyTo}`);
            if (!comment) return;
            event.preventDefault();
            comment.after(container);
            const draftKey = button.dataset.replyDraft || button.dataset.replyTo;
            flushSync(() =>
                setReply({
                    commentId: button.dataset.replyTo,
                    draftKey,
                    value:
                        drafts.current[draftKey] ??
                        (button.dataset.replyUsername ? `@${button.dataset.replyUsername}, ` : ""),
                    focusKey: ++sequence.current,
                }),
            );
            container.scrollIntoView({ block: "nearest" });
        };
        document.addEventListener("click", open);
        return () => {
            document.removeEventListener("click", open);
            container.remove();
        };
    }, []);

    const sendReply = async (event) => {
        event.preventDefault();
        const { commentId, draftKey } = reply;
        const text = event.currentTarget.elements.text.value;
        let data;
        setIsSending(true);
        if (errors[draftKey]) setErrors((current) => ({ ...current, [draftKey]: null }));
        try {
            data = await ClubApi.postForm(createReplyUrl, { reply_to_id: commentId, text });
        } catch (failure) {
            // ClubApi throws a plain Error with the reason, everything else means that there was no valid response
            const message =
                failure.name === "Error"
                    ? failure.message
                    : "🤷‍♂️ Сервер не ответил. Текст на месте, попробуй отправить ещё раз";
            setErrors((current) => ({ ...current, [draftKey]: message }));
            return;
        } finally {
            setIsSending(false);
        }

        // another form could be opened while this reply was being sent
        delete drafts.current[draftKey];
        flushSync(() => setReply((current) => (current?.draftKey === draftKey ? null : current)));

        document.getElementById(`replies-${commentId}`).insertAdjacentHTML("beforeend", data.html);
        const comment = document.getElementById(`comment-${data.comment.id}`);
        App.stylizeExternalLinks(comment);
        App.initializeImageZoom(comment);
        App.initializePostActions(comment);
        mountIslands(comment);

        // history.replaceState doesn't update :target, but location.replace jumps to it and drops the focus
        const { activeElement } = document;
        const { scrollY } = window;
        location.replace(`#${comment.id}`);
        history.replaceState({ isCommentSent: true }, ""); // survives a reload, see App.stabilizeAnchor
        activeElement.focus({ preventScroll: true });
        window.scrollTo({ top: scrollY, behavior: "instant" });
        comment.scrollIntoView({
            behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth",
        });
    };

    if (!reply) return null;
    return createPortal(
        <form
            className="form reply-form-form"
            id="comment-reply-form"
            noValidate
            aria-busy={isSending}
            onSubmit={sendReply}
        >
            <div className="reply-form">
                <div className="reply-form-avatar">
                    <div className="avatar">
                        <img src={avatarUrl} alt={`Аватар ${username}`} loading="lazy" />
                    </div>
                </div>
                <div className="reply-form-body comment-form-editor-container" inert={isSending}>
                    <MarkdownEditor
                        key={`${reply.draftKey}-${reply.focusKey}`}
                        value={reply.value}
                        focused
                        onChange={(text) => {
                            drafts.current[reply.draftKey] = text;
                        }}
                    />
                    <div className="reply-form-footer">
                        <label className="reply-form-attach-image">
                            <input type="file" name="attach-image" />
                            <i className="fa fa-image" />
                        </label>
                    </div>
                </div>
                <div className="reply-form-button">
                    <button type="submit" className="button button-small" disabled={isSending}>
                        Отправить
                    </button>
                </div>
                {errors[reply.draftKey] && (
                    <div role="alert" className="reply-form-error">
                        {errors[reply.draftKey]}
                    </div>
                )}
            </div>
        </form>,
        target.current,
    );
}
