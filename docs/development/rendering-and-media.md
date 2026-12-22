# Markdown, uploads and social previews

## Output formats

Posts and comments store source text and can cache rendered HTML. Choose the target renderer in `common/markdown/markdown.py`. Use `markdown_text` for Club HTML, `markdown_tg` for Telegram, `markdown_email` for email and `markdown_plain` for plain text. `common/messages.py` renders Django templates from `templates/messages/`.

Keep provider URL parsing in `common/embeds.py` and output-specific markup in each renderer. Preserve ordinary inline links when changing standalone embeds. Check link posts and Markdown separately. Browser HTML, email and Telegram support different markup.

Both [RSS feeds](../../posts/rss.py) use `markdown_email` for Markdown posts the reader can open so readers receive inline images and links without browser-only embeds. Limit previews to 5,000 text characters without breaking HTML tags. For all posts, select the [permitted source](../community/feeds-and-ranking.md#wider-distribution) before parsing. Check `can_view` and, for private bodies, the session reader and `get_access_denied_reason`. For weekly digest bodies and public Open Graph summaries, remove styles, scripts and markup, separate cells and paragraphs, then escape up to 5,000 text characters. Instantiate each feed per request and keep responses private, non-cacheable and varied by cookie. Never fall back to `Post.description`, which comes from cached body HTML.

## Image paths

The editor in `frontend/src/lib/markdown-editor.js` posts multipart `media` to the configured upload endpoint and reads `uploaded`. Keep the form value compatible with the stored Markdown or image URL.

For server-side uploads use `upload_image_multipart` in `common/images.py`. It sends image data with resize and conversion options and returns the first uploaded URL. `upload_image_from_url` handles remote sources and returns the original input in debug mode or without upload configuration. Reuse URL safety checks.

## Social cards

The `og_image` template tag in `posts/templatetags/posts.py` selects the advertised URL. Without a generator it falls back to a post image or `OG_IMAGE_DEFAULT`. The screenshot page uses `show_post_og` and `templates/posts/og.html`. It excludes drafts and deleted posts, scans Markdown images and gives the explicit post image priority for non-link posts. Its supported background formats are narrower than general Markdown images.

Check URL selection separately from the rendered card. For renderer changes check cached and freshly rendered content, missing images and each affected output format.
