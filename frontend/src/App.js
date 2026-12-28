import Lightense from "lightense-images";

import ClubApi from "./lib/api.service";
import { parseAndRenderMentions } from "./lib/mentions";
import { isCommunicationForm } from "./lib/utils";
import { getCollapsedCommentThreadsSet, collapseCommentThread } from "./lib/comments";

const App = {
    onCreate() {
        this.initializeNavigation();
        this.initializeFavicon();
        this.stylizeExternalLinks();
    },
    async onMount() {
        this.initializeMentions();
        this.initializeImageZoom();
        this.blockCommunicationFormsResubmit();
        this.restoreCommentThreadsState();
        this.stabilizeAnchor();
        this.initializePostActions();

        await this.initializeMarkdownEditor();
    },
    initializeMentions() {
        const url = document.body.dataset.usersUrl;
        if (url) parseAndRenderMentions(url);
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

        const { createFullMarkdownEditor } = await import("./lib/markdown-editor");
        return elements.map(createFullMarkdownEditor);
    },
    stylizeExternalLinks() {
        const internal = location.hostname.replace(/^www\./, "");

        const links = [...document.getElementsByTagName("a")];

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
    initializeImageZoom() {
        Lightense(document.querySelectorAll(".text-body figure img"), {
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
        const target = document.querySelector(":target");
        if (!target) return;

        if (document.readyState !== "complete") {
            await new Promise((resolve) => window.addEventListener("load", resolve, { once: true }));
        }
        await document.fonts.ready;

        target.scrollIntoView({ block: "start", behavior: "instant" });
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
    initializePostActions() {
        document.querySelectorAll(".js-post-action").forEach((link) => {
            link.addEventListener("click", async (e) => {
                e.preventDefault();

                const confirmMsg = link.dataset.confirm;
                if (confirmMsg && !confirm(confirmMsg)) {
                    return;
                }

                const response = await ClubApi.fetch(link.href, { method: "POST" });
                if (response.status === 403 && response.headers.get("Content-Type")?.includes("application/json")) {
                    const { error } = await response.json();
                    alert(error.message);
                    return;
                }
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
