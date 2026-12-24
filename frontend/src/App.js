import Lightense from "lightense-images";

import { mountIslands } from "./core/islands";
import ClubApi from "./lib/api.service";
import { isCommunicationForm } from "./lib/utils";
import { getCollapsedCommentThreadsSet, collapseCommentThread } from "./lib/comments";

const INITIAL_SYNC_DELAY = 50;

const App = {
    onCreate() {
        this.initializeNavigation();
        this.initializeFavicon();
        this.stylizeExternalLinks();
    },
    async onMount() {
        this.initializeImageZoom();
        this.blockCommunicationFormsResubmit();
        this.initializeCommentForm();
        this.restoreCommentThreadsState();
        this.stabilizeAnchor();
        this.initializePostActions();

        const registeredEditors = await this.initializeMarkdownEditor();

        setTimeout(function () {
            registeredEditors.forEach((editor) => {
                // textarea value after navigation might be restored after codemirror inited
                if (editor.element.value && !editor.codemirror.getValue()) {
                    editor.codemirror.setValue(editor.element.value);
                }
            });
        }, INITIAL_SYNC_DELAY);
    },
    initializeFavicon() {
        const svgFavicon = document.querySelector('link[type="image/svg+xml"]');
        if (!svgFavicon) return;

        const mediaQueryList = window.matchMedia("(prefers-color-scheme: dark)");

        const setFaviconHref = (e) => {
            const isDark = e.matches;
            svgFavicon.href = isDark ? "/static/images/favicon/favicon-dark.svg" : "/static/images/favicon/favicon.svg";
        };

        setFaviconHref(mediaQueryList);
        mediaQueryList.addEventListener("change", setFaviconHref);
    },
    async initializeMarkdownEditor() {
        const elements = [...document.querySelectorAll(".markdown-editor-full")];
        if (!elements.length) return [];

        const [
            { default: EasyMDE },
            { createFileInput, createMarkdownEditor, handleFormSubmissionShortcuts, imageUploadOptions },
        ] = await Promise.all([import("easymde"), import("./lib/markdown-editor")]);
        const fullMarkdownEditors = elements.reduce(
            (editors, element) => {
                const fileInputEl = createFileInput({ allowedTypes: imageUploadOptions.allowedTypes });
                const editor = createMarkdownEditor(element, {
                    autosave: {
                        enabled: false,
                    },
                    hideIcons: ["preview", "side-by-side", "fullscreen", "guide"],
                    showIcons: ["heading-2", "code"],
                    toolbar: [
                        {
                            name: "bold",
                            action: EasyMDE.toggleBold,
                            className: "fa fa-bold",
                            title: "Bold",
                        },
                        {
                            name: "italic",
                            action: EasyMDE.toggleItalic,
                            className: "fa fa-italic",
                            title: "Italic",
                        },
                        {
                            name: "header",
                            action: EasyMDE.toggleHeadingSmaller,
                            className: "fas fa-heading",
                            title: "Heading",
                        },
                        {
                            name: "quote",
                            action: EasyMDE.toggleBlockquote,
                            className: "fas fa-quote-right",
                            title: "Quote",
                        },
                        "|",
                        {
                            name: "list",
                            action: EasyMDE.toggleUnorderedList,
                            className: "fas fa-list",
                            title: "List",
                        },
                        {
                            name: "url",
                            action: EasyMDE.drawLink,
                            className: "fas fa-link",
                            title: "Insert URL",
                        },
                        {
                            name: "image",
                            action: EasyMDE.drawImage,
                            className: "fas fa-image",
                            title: "Insert an image",
                        },
                        {
                            name: "upload-file",
                            action: () => {
                                fileInputEl.click();
                            },
                            className: "fa fa-paperclip",
                            title: "Upload image",
                        },
                        {
                            name: "code",
                            action: EasyMDE.toggleCodeBlock,
                            className: "fas fa-code",
                            title: "Insert code",
                        },
                    ],
                });

                editor.element.form.addEventListener("keydown", handleFormSubmissionShortcuts);
                inlineAttachment.editors.codemirror4.attach(editor.codemirror, { ...imageUploadOptions, fileInputEl });

                return [...editors, editor];
            },
            []
        );

        return fullMarkdownEditors;
    },
    stylizeExternalLinks(root = document) {
        const internal = location.hostname.replace(/^www\./, "");

        const links = [...root.getElementsByTagName("a")];

        links.forEach((link) => {
            if (!link.hostname || link.hostname.replace(/^www\./, "") === internal) return;

            // open external link in new tab
            link.setAttribute("target", "_blank");
            link.setAttribute("rel", "noopener");

            // insert favicon img
            const domain = link.host.split(":")[0];
            const img = document.createElement("img");
            img.src = `https://www.google.com/s2/favicons?domain=${domain}&sz=32`;
            img.className = "link-favicon";
            img.loading = "lazy";
            img.onerror = function () { this.remove(); };
            link.insertBefore(img, link.firstChild);
        });
    },
    initializeImageZoom(root = document) {
        Lightense(root.querySelectorAll(".text-body figure img"), {
            time: 100,
            padding: 40,
            offset: 40,
            keyboard: true,
            cubicBezier: "cubic-bezier(.2, 0, .1, 1)",
            background: "rgba(0, 0, 0, .4)",
            zIndex: 1e6,
        });
    },
    blockCommunicationFormsResubmit() {
        [...document.querySelectorAll("form")].filter(isCommunicationForm).forEach((form) => {
            form.addEventListener("submit", () => {
                const submitButton = form.querySelector('button[type="submit"]');

                if (!submitButton) {
                    return;
                }

                submitButton.setAttribute("disabled", true);
            });
        });
    },
    initializeCommentForm() {
        const form = document.querySelector(".post-comments-form form");
        if (!form) return;

        const body = form.querySelector(".comment-form-body");
        const error = form.querySelector(".comment-form-error");
        const submitButton = form.querySelector('button[type="submit"]');

        form.noValidate = true;
        form.addEventListener("submit", async (event) => {
            event.preventDefault();

            const formData = new FormData(form);
            formData.delete("attach-image");
            let data;

            form.ariaBusy = "true";
            body.inert = true;
            submitButton.disabled = true;
            error.textContent = "";
            try {
                data = await ClubApi.postForm(form.action, formData);
            } catch (failure) {
                // ClubApi throws a plain Error with the reason, everything else means that there was no valid response
                error.textContent =
                    failure.name === "Error"
                        ? failure.message
                        : "🤷‍♂️ Сервер не ответил. Текст на месте, попробуй отправить ещё раз";
                return;
            } finally {
                form.ariaBusy = "false";
                body.inert = false;
                submitButton.disabled = false;
            }

            form.reset();
            document.querySelector(".js-first-comment-invite")?.remove();

            // an open reply form belongs to the comment above it
            const list = document.querySelector(".post-comments-list");
            const firstNotPinned = list.querySelector(":scope > :not([data-pinned], .reply-form-container)");
            if (formData.get("post_comment_order") === "-created_at" && firstNotPinned) {
                firstNotPinned.insertAdjacentHTML("beforebegin", data.html);
            } else {
                list.insertAdjacentHTML("beforeend", data.html);
            }

            const comment = document.getElementById(`comment-${data.comment.id}`);
            this.stylizeExternalLinks(comment);
            this.initializeImageZoom(comment);
            this.initializePostActions(comment);
            mountIslands(comment);

            // the same way to update :target and keep the focus as in ReplyForm.jsx
            const { activeElement } = document;
            const { scrollY } = window;
            location.replace(`#${comment.id}`);
            history.replaceState({ isCommentSent: true }, ""); // survives a reload, see stabilizeAnchor
            activeElement.focus({ preventScroll: true });
            window.scrollTo({ top: scrollY, behavior: "instant" });
            comment.scrollIntoView({
                behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth",
            });
        });
    },
    restoreCommentThreadsState() {
        const comments = document.querySelectorAll(".reply, .comment");
        const collapsedSet = getCollapsedCommentThreadsSet();
        for (const comment of comments) {
            if (collapsedSet.has(comment.id)) {
                collapseCommentThread(comment);
            }
        }
    },
    async stabilizeAnchor() {
        // Chrome sets :target later than this code runs and restores the scroll position inaccurately,
        // so after a reload the page with a just sent comment has to wait for its target
        if (!document.querySelector(":target") && !history.state?.isCommentSent) return;

        if (document.readyState !== "complete") {
            await new Promise((resolve) => window.addEventListener("load", resolve, { once: true }));
        }
        await document.fonts.ready;

        document.querySelector(":target")?.scrollIntoView({ block: "start", behavior: "instant" });
    },
    initializeNavigation() {
        const app = document.getElementById("app");
        const header = app?.querySelector(".menu-full");
        const navigation = document.getElementById("site-navigation");
        const menuButton = document.getElementById("mobile-menu-toggle");
        if (!header || !navigation || !menuButton) return;

        const searchButton = document.getElementById("mobile-search-toggle");
        const mobileMenu = window.matchMedia("(max-width: 570px)");
        const mobileSearch = window.matchMedia("(max-width: 700px)");

        menuButton.addEventListener("click", () => {
            if (!mobileMenu.matches) return;
            app.classList.remove("mobile-search-opened");
            app.classList.toggle("mobile-menu-opened");
        });
        searchButton?.addEventListener("click", () => {
            if (!mobileSearch.matches) return;
            app.classList.remove("mobile-menu-opened");
            if (app.classList.toggle("mobile-search-opened")) document.getElementById("menu-search-input").focus();
        });
        document.addEventListener("keydown", (event) => {
            if (event.key !== "Escape" || event.defaultPrevented) return;
            if (!header.contains(event.target) && !navigation.contains(event.target)) return;
            const button = app.classList.contains("mobile-search-opened") ? searchButton
                : app.classList.contains("mobile-menu-opened") ? menuButton : null;
            app.classList.remove("mobile-menu-opened", "mobile-search-opened");
            button?.focus();
        });
        mobileMenu.addEventListener("change", () => app.classList.remove("mobile-menu-opened"));
        mobileSearch.addEventListener("change", () => app.classList.remove("mobile-search-opened"));
        window.addEventListener("pageshow", () => app.classList.remove("mobile-menu-opened", "mobile-search-opened"));
    },
    initializePostActions(root = document) {
        root.querySelectorAll(".js-post-action").forEach((link) => {
            link.addEventListener("click", async (e) => {
                e.preventDefault();

                const confirmMsg = link.dataset.confirm;
                if (confirmMsg && !confirm(confirmMsg)) {
                    return;
                }

                const response = await fetch(link.href, { method: "POST" });
                if (response.redirected) {
                    window.location.href = response.url;
                } else {
                    window.location.reload();
                }
            });
        });
    },
};

export default App;
