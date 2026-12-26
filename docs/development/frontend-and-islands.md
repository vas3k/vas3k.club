# Django pages, React islands and CSS

## Page lifecycle

Django owns navigation, HTML, initial data and form submission. Use native controls and small JS behaviors for simple interactions. For stateful UI, mount an independent function component. Keep plain JavaScript and JSX with Vite’s native pipeline. Keep the existing multi-page architecture. Do not introduce an SPA, client router, global store, TypeScript, Babel or a separate test transpiler.

1. Put a default export in `frontend/src/components/<Name>.jsx`. The glob in `frontend/src/core/islands.js` discovers top-level JSX files. Browser helpers live under `frontend/src/lib/`.
2. In the Django template use `{% load react %}` and `{% react "Name" prop_name=value %}`. The tag escapes JSON and camel-cases top-level keyword names. Shape nested fields explicitly and pass only data visible to this viewer.
3. `frontend/src/main.js` starts the loader. It finds unmounted `data-island` elements, imports the matching file and mounts a root. `data-prop-*` overrides are strings and `data-json-*` overrides are parsed JSON.
4. Preserve named inputs and bound values across invalid submissions. Use `ClubApi` for JSON actions and named Django URLs. Keep normal POST redirects, moderator actions, OpenID and RSS/JSON outputs independent of the browser bundle.

## Interaction

Derive values during render and handle actions in event handlers. Use effects for external systems. Mirror props in state only for explicitly initial values. Clean up listeners, timers, object URLs, requests, Mapbox and EasyMDE instances. Preserve existing map algorithms and hidden coordinates.

Share [mention autocomplete](search-and-derived-data.md#people-search) through `frontend/src/lib/mentions.js` for post composition and both reply inputs. Keep it off Godmode fields. On desktop, preview resolved mentions with CodeMirror marks. Reveal the original slug for editing and keep it in drafts, clipboard and submitted Markdown. Reuse local authors and batch missing profiles. Leave mobile inputs unchanged.

Keep `@slug` in Markdown, editors and cached HTML. Start `this.initializeMentions()` first in `App.onMount()` without waiting for the API. On member pages, `parseAndRenderMentions` in `frontend/src/lib/mentions.js` upgrades matching profile links inside `.text-body`. Use the [batch user lookup](search-and-derived-data.md#people-search). Show a linked `@Full Name` instead of an avatar at the start of each Markdown body. Keep avatars on later mentions, including those starting a new paragraph. Leave unresolved links clickable. Render profile and badge bios with `markdown_without_mentions` so Telegram handles stay plain text.

Preserve reply drafts, mentions, uploads and the pending click handler during lazy loading. Focus within the opening interaction on mobile. Keep the native textarea path in `MarkdownEditor.jsx` for iOS, touch iPads, Android and narrow screens. Keep `App.js` limited to page initialization. Load EasyMDE and attachments through `frontend/src/lib/markdown-editor.js`. Full post and intro editors use `.markdown-editor-full` with mobile `contenteditable` input. EasyMDE syncs the underlying textarea before dispatching `input` for counters and drafts. When switching replies, remove pending upload placeholders from the old draft and ignore late completions. Call both `cleanup()` and `toTextArea()` when unmounting a comment editor. Scope the sticky post toolbar to `.compose-form-text` because Godmode shares the initializer. Reuse the attachment file picker for images. Wrap each nonempty selected line in an [inline spoiler](rendering-and-media.md#markdown-spoilers) without prompting. With no selection, start a block with `>! `. Insert links, tables and [columns](rendering-and-media.md#markdown-columns) as Markdown. Reply portals affect layout, including `.reply-form-container` in the battle `reply-form` grid area. Support touch, keyboard and pointer input equally. Use real controls, accessible labels, visible errors, IME-safe shortcuts and reduced-motion support.

In EasyMDE, preview image-only column blocks below the closing braces using the shared Markdown column styles. Keep source lines editable. Use CodeMirror line widgets for both individual images and groups. Leave EasyMDE’s built-in previews disabled to avoid repeated loads on every layout update. Keep fenced code out of previews.

Keep ordinary list continuation and code indentation in CodeMirror. Enter continues quote, spoiler and list markers. Enter on an empty marker exits one level. Shift+Enter inserts a newline without markers. Tab and Shift+Tab adjust nesting, including selected lines. Indent lists inside quote markers. Start a nested ordered list at 1 and resume the parent numbering on outdent.

## Styling and build

- Read `theme.css`, `base.css`, `layout.css` and relevant feature styles under `frontend/static/css/`. Reuse existing widgets and primitives such as `content`, `block`, `block-header`, `button`, `form-row` and `text-body`. Keep tokens in `theme.css`, shared primitives in `base.css` and grids in `layout.css`. Style Headless UI with Club CSS. Prefer shared classes over duplicate rules or new inline styles. Avoid new UI kits, CSS frameworks and parallel design systems.
- Import new feature rules from `components/<feature>.css` in `index.css`. Leave legacy `components.css` alone. Preserve indented, flat selectors for children and modifiers. Do not flatten the hierarchy or convert it to Sass, CSS nesting or a new naming scheme. Follow the existing 570px mobile breakpoint and light, system and dark themes. Keep `templates/layout.html` and `ThemeSwitcher.jsx` aligned.
- Use `{% static %}` for assets under `frontend/static/images/` and `frontend/static/webfonts/`. Keep styles and images out of `frontend/src/`. Django Vite loads the JS and CSS entries. Verify bundle changes with `make build-frontend`. Generated `frontend/static/dist/` is build output.
