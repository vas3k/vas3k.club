# Markdown, uploads and social previews

## Output formats

Posts and comments store source text and can cache rendered HTML. Choose the target renderer in `common/markdown/markdown.py`. Use `markdown_text` for Club HTML, `markdown_tg` for Telegram, `markdown_email` for email and `markdown_plain` for plain text. `common/messages.py` renders Django templates from `templates/messages/`.

Keep provider URL parsing in `common/embeds.py` and output-specific markup in each renderer. Preserve ordinary inline links when changing standalone embeds. Check link posts and Markdown separately. Browser HTML, email and Telegram support different markup.

Keep shared post and comment styles in `frontend/static/css/components/markdown.css`. Keep headings and links bold, with responsive heading spacing. Derive secondary text from theme colors and preserve link and media contrast inside quotes. Check explicit and automatic dark mode. Wide tables scroll inside the text column. Render tables as HTML on the website and in email. Keep table source as literal Markdown for Telegram and plain text, including inline syntax inside cells.

Both [RSS feeds](../../posts/rss.py) use `markdown_email` for public posts so readers receive inline images and links without browser-only embeds. Limit previews to 5,000 text characters without breaking HTML tags.

## Link previews

`LinkPreview.jsx` requests metadata from LinkMetadata on URL input. Only the browser fetches the preview. Render the card and its three hidden fields from the same React state. Treat them as untrusted hints and restore validated values on form errors. `PostLinkForm` bounds text, accepts HTTP(S) image URLs and preserves unrelated metadata. Keep the old preview and favicon on unchanged URLs. A replacement URL clears the old preview even when the lookup fails. Publishing must also work without JavaScript. Render players from the post URL independently of preview metadata.

## Embedded players

Link summaries and Markdown share `templates/posts/embeds/iframe.html`. Leave TikTok URLs as ordinary links. Keep YouTube Shorts at 9:16. Outside columns on desktop, cap their height at 120% of the content width and 80% of the viewport. Keep SoundCloud tracks compact and preserve the taller player for playlists and Spotify.

## Markdown spoilers

Use Mistune’s spoiler plugin. Prefix every line of a block with `>!`, including blank lines. On the site, only a first-line `>! # Title` sets the plain-text summary. Otherwise use “Спойлер”. Use `>!text!<` inside a paragraph. Reveal inline spoilers once on click, Enter or Space. Hover and focus alone keep them hidden. Only Club HTML hides the content. Other formats render the body normally. Spoilers do not affect image selection.

## Markdown columns

Use matching `{{` and `}}` or `{{{` and `}}}` on separate lines. Each nonempty line inside is one inline Markdown cell. The [Mistune plugin](../../common/markdown/plugins/columns.py) keeps ordinary paragraphs for email, RSS, Telegram and plain text. [Markdown CSS](../../frontend/static/css/components/markdown.css) centers incomplete rows. Stack all cells on phones, including landscape. Use two columns on touch tablets and keep the requested two or three on desktop.

## Image paths

Let the text grid item stretch across its tracks. Size-contained figures cannot supply an intrinsic width for image-only posts. Keep figures within the text column unless explicitly marked `.image-wide`. At desktop widths, cap standalone Markdown images and native videos in posts and comments at `120cqw` of their own figure. Leave media inside `.text-columns` uncapped and ignore `.image-wide` there. EasyMDE uses background previews with padding for height. Limit that padding to the editor width on desktop. Check Lightense with the image wrapped during zoom.

The shared uploader in `frontend/src/vendor/inline-attachment/index.js` posts multipart `media` to the configured upload endpoint and reads the first URL from `uploaded`, which can be a list even for a single file. Use the drop coordinates for dragged files and the selection for paste and file picking. In CodeMirror, replace only the marked upload placeholder so edits and the cursor survive asynchronous completion. Keep the form value compatible with the stored Markdown or image URL.

For server-side uploads use `upload_image_multipart` in `common/images.py`. It sends image data with resize and conversion options and returns the first uploaded URL. Accept uploaded files directly without downloading user-supplied URLs.

## Social cards

The `og_image` template tag in `posts/templatetags/posts.py` selects the advertised URL. Without a generator it falls back to a post image or `OG_IMAGE_DEFAULT`. The screenshot page uses `show_post_og` and `templates/posts/og.html`. It excludes drafts and deleted posts, scans Markdown images and gives the explicit post image priority for non-link posts. Its supported background formats are narrower than general Markdown images.

Check URL selection separately from the rendered card. For renderer changes check cached and freshly rendered content, missing images and each affected output format.
