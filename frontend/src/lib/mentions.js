import ClubApi from "./api.service";

// Resolve existing @slug links in batches so cached Markdown keeps working without a re-render.
export async function parseAndRenderMentions(url) {
    const links = new Map();

    for (const link of document.querySelectorAll('.text-body a[href^="/user/"]')) {
        const slug = link.textContent.slice(1);
        if (!link.textContent.startsWith("@") || link.getAttribute("href") !== `/user/${slug}/`) continue;
        if (!links.has(slug)) links.set(slug, []);
        links.get(slug).push(link);
    }

    const slugs = [...links.keys()];

    for (let i = 0; i < slugs.length; i += 300) {
        const batch = slugs.slice(i, i + 300);
        const data = await ClubApi.postForm(url, batch.map(slug => ["slugs", slug])).catch(() => null);
        if (!data) continue;

        for (const user of data.users) {
            const fullName = user.full_name.trim();
            if (!fullName) continue;

            for (const link of links.get(user.slug) ?? []) {
                if (!link.isConnected) continue;

                link.classList.add("user-mention");
                link.title = "@" + user.slug;

                let startsText = true;
                for (let node = link; !node.matches(".text-body"); node = node.parentElement) {
                    if (node.previousElementSibling || node.previousSibling?.textContent.trim()) {
                        startsText = false;
                        break;
                    }
                }

                if (startsText) {
                    const prefix = document.createElement("span");
                    prefix.className = "user-mention-prefix";
                    prefix.textContent = "@";
                    link.replaceChildren(prefix, fullName);
                    continue;
                }

                const avatar = document.createElement("img");
                avatar.alt = "";
                avatar.loading = "lazy";
                avatar.src = user.avatar;

                const [first, ...rest] = fullName.split(/\s+/);
                const name = document.createElement("span");
                name.append(avatar, first);
                link.replaceChildren(name);
                if (rest.length) link.append(" " + rest.join(" "));
            }
        }
    }
}

export function attachMentions(input, cm) {
    const field = cm ? cm.getInputField() : input;
    const menu = document.createElement("div");
    menu.className = "mention-autocomplete-hint";
    const authors = new Map();
    document.querySelectorAll(".comment-header-author-name[data-author-slug]").forEach((link) => {
        if (link.dataset.authorDeleted === "1") return;
        const slug = link.dataset.authorSlug;
        const avatar = link.closest(".reply, .comment")?.querySelector(".reply-avatar img, .comment-side-avatar img")?.src;
        authors.set(slug, { slug, full_name: link.textContent.trim(), avatar });
    });

    let active;
    let timer;
    let index = 0;
    const close = () => {
        clearTimeout(timer);
        active = null;
        menu.remove();
    };
    const insert = (user) => {
        if (!active) return;
        const { from, to } = active;
        close();
        if (cm) {
            cm.replaceRange(user.slug + " ", from, to);
            cm.focus();
        } else {
            input.setRangeText(user.slug + " ", from, to, "end");
            input.dispatchEvent(new Event("input", { bubbles: true }));
            input.focus();
        }
    };
    const highlight = (next) => {
        menu.children[index]?.classList.remove("mention-autocomplete-hint__option--suggested");
        index = Math.max(0, Math.min(next, menu.children.length - 1));
        menu.children[index].classList.add("mention-autocomplete-hint__option--suggested");
    };
    const show = (users) => {
        if (!users.length) return;
        active.users = users;
        menu.replaceChildren();
        for (const user of users) {
            const option = document.createElement("div");
            option.className = "mention-autocomplete-hint__option";
            const avatar = document.createElement("img");
            avatar.className = "mention-autocomplete-hint__option-avatar";
            avatar.src = user.avatar || "https://i.vas3k.club/v.png";
            avatar.alt = "";
            const name = document.createElement("span");
            name.className = "mention-autocomplete-hint__option-name";
            const slug = document.createElement("small");
            slug.textContent = "@" + user.slug;
            name.append(user.full_name + " ", slug);
            option.append(avatar, name);
            option.onpointerdown = (event) => event.preventDefault();
            option.onclick = () => insert(user);
            menu.append(option);
        }
        highlight(users.findIndex((user) => user.slug === active.selectedSlug));
        const coords = cm ? cm.cursorCoords(active.to, "window") : input.getBoundingClientRect();
        const viewport = window.visualViewport;
        const height = viewport?.height || innerHeight;
        const offset = viewport?.offsetTop || 0;
        const above = coords.bottom > offset + height - 160 && coords.top > offset + height / 2;
        const top = above ? coords.top : Math.max(offset, Math.min(coords.bottom, offset + height - 160));
        menu.style.top = top + "px";
        menu.style.transform = above ? "translateY(-100%)" : "none";
        menu.style.setProperty("--available-height", (above ? top - offset : offset + height - top) + "px");
        menu.style.left = Math.max(12, Math.min(coords.left, innerWidth - 280)) + "px";
        document.body.append(menu);
    };
    const update = () => {
        close();
        const to = cm ? cm.getCursor() : input.selectionStart;
        const before = cm ? cm.getLine(to.line).slice(0, to.ch) : input.value.slice(0, to);
        const match = before.match(/(?:^|\s)@([^\s@]*)$/);
        if (!match) return;
        const sample = match[1];
        const from = cm ? { line: to.line, ch: to.ch - sample.length } : to - sample.length;
        const request = { from, to };
        active = request;
        const needle = sample.toLowerCase();
        const local = [...authors.values()]
            .filter((user) => user.slug.toLowerCase().startsWith(needle) ||
                user.full_name.toLowerCase().split(/\s+/).some((word) => word.startsWith(needle)))
            .sort((a, b) => a.full_name.localeCompare(b.full_name));
        show(local);
        if (sample.length < 2) return;

        timer = setTimeout(async () => {
            try {
                const { users } = await ClubApi.get(`/search/users.json?q=${encodeURIComponent(sample)}`);
                if (active !== request) return;
                const matches = new Map(local.map((user) => [user.slug, user]));
                for (const user of users) matches.set(user.slug, user);
                show([...matches.values()].sort((a, b) =>
                    Number(b.slug.toLowerCase() === needle) - Number(a.slug.toLowerCase() === needle),
                ).slice(0, 25));
            } catch {
                // Keep local suggestions available offline.
            }
        }, 250);
    };
    const keydown = (event) => {
        if (!active || event.ctrlKey || event.metaKey || event.isComposing) return;
        if (!active.users && event.key !== "Escape") return;
        if (!["ArrowDown", "ArrowUp", "Enter", "Tab", "Escape"].includes(event.key)) return;
        event.preventDefault();
        event.stopPropagation();
        if (event.key === "Escape") return close();
        if (event.key === "Enter" || event.key === "Tab") return insert(active.users[index]);
        highlight(index + (event.key === "ArrowDown" ? 1 : -1));
        active.selectedSlug = active.users[index].slug;
        menu.children[index].scrollIntoView({ block: "nearest" });
    };
    const checkCursor = () => {
        if (!active) return;
        const cursor = cm ? cm.getCursor() : input.selectionStart;
        if (cm ? cursor.line !== active.to.line || cursor.ch !== active.to.ch : cursor !== active.to) close();
    };

    input.addEventListener("input", update);
    field.addEventListener("keydown", keydown, true);
    field.addEventListener("blur", close);
    if (cm) cm.on("cursorActivity", checkCursor);
    else input.addEventListener("selectionchange", checkCursor);
    return () => {
        close();
        input.removeEventListener("input", update);
        field.removeEventListener("keydown", keydown, true);
        field.removeEventListener("blur", close);
        if (cm) cm.off("cursorActivity", checkCursor);
        else input.removeEventListener("selectionchange", checkCursor);
    };
}
