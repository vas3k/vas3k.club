import { useEffect, useEffectEvent, useRef, useState } from "react";
import { createPortal } from "react-dom";
import CommentToolbar from "./CommentToolbar";
import { openLinkDialog } from "./LinkDialog";
import { attachMentions } from "../lib/mentions";
import { createMarkdownEditor, handleFormSubmissionShortcuts } from "../lib/markdown-editor";
import { attachUploads } from "../vendor/inline-attachment";
import { isMobile } from "../lib/utils";

export default function MarkdownEditor({ value = "", focused = false, onChange, className = "", markdownGuideUrl }) {
    const textarea = useRef(null);
    const picker = useRef(null);
    const [tools, setTools] = useState(null);
    const notifyChange = useEffectEvent((text) => onChange?.(text));

    useEffect(() => {
        const input = textarea.current;
        const form = input.form;
        const fileInput = picker.current;
        let mde;
        const notify = () => notifyChange(input.value);
        const grow = () => {
            input.style.height = "auto";
            input.style.height = `${input.scrollHeight}px`;
        };

        const onEditorChange = () => {
            if (!mde) grow();
            notify();
        };
        if (isMobile()) {
            grow();
            if (focused) {
                input.focus();
                input.setSelectionRange(input.value.length, input.value.length);
            }
        } else {
            mde = createMarkdownEditor(input, { toolbar: false });
            if (focused) {
                mde.codemirror.focus();
                mde.codemirror.execCommand("goDocEnd");
            }
        }
        const target = form?.querySelector(".comment-tools");
        if (target) setTools({ target, input, fileInput, cm: mde?.codemirror });
        const detachMentions = attachMentions(input, mde?.codemirror);
        const detachUpload = attachUploads(input, fileInput, mde?.codemirror);
        input.addEventListener("input", onEditorChange);
        form?.addEventListener("keydown", handleFormSubmissionShortcuts);
        return () => {
            detachMentions();
            form?.removeEventListener("keydown", handleFormSubmissionShortcuts);
            input.removeEventListener("input", onEditorChange);
            const draft = input.value;
            detachUpload();
            if (input.value !== draft) notify();
            mde?.cleanup();
            mde?.toTextArea();
        };
    }, []);

    return (
        <div className={className}>
            <div className="comment-markdown-editor">
                <textarea
                    ref={textarea}
                    name="text"
                    onKeyDown={event => {
                        if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
                            event.preventDefault();
                            openLinkDialog(event.currentTarget);
                        }
                    }}
                    required
                    maxLength={20000}
                    placeholder="Напишите ответ..."
                    defaultValue={value}
                />
                <input type="file" hidden ref={picker} name="attach-image" />
                {tools && createPortal(
                    <CommentToolbar {...tools} markdownGuideUrl={markdownGuideUrl} />, tools.target,
                )}
            </div>
        </div>
    );
}
