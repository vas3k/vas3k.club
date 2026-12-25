import html
import re

import mistune
from mistune.util import striptags

from common.embeds import parse_embed_url
from common.markdown.common import split_title_and_css_classes

RICH_MEDIA_LIMIT = 50
RICH_PHOTO_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")
RICH_VIDEO_EXTENSIONS = (".gif", ".mp4", ".mov")

MEDIA_BLOCK_START = "\x00TG_MEDIA_START\x00"
MEDIA_BLOCK_END = "\x00TG_MEDIA_END\x00"
MEDIA_BLOCK_RE = re.compile(rf"{re.escape(MEDIA_BLOCK_START)}(.*?){re.escape(MEDIA_BLOCK_END)}", re.DOTALL)
MEDIA_SRC_RE = re.compile(r'src="([^"]+)"')


class TelegramRenderer(mistune.HTMLRenderer):
    def __init__(self, *args, **kwargs):
        super().__init__()

    def link(self, text, url, title=None):
        text, _ = split_title_and_css_classes(text or "")
        return super().link(text, url, title)

    def image(self, text, url, title=None):
        safe = self.safe_url(url)
        if text:
            return f'<a href="{safe}">🏞 «{html.escape(text)}»</a>'
        else:
            return f'<a href="{safe}">🏞🔗</a>'

    def strikethrough(self, text):
        return f"<s>{text}</s>"

    def linebreak(self):
        return "\n"

    def paragraph(self, text):
        return text + "\n\n"

    def heading(self, text, level, **attrs):
        return f"<b>{text}</b>\n\n"

    def newline(self):
        return "\n"

    def list(self, text, ordered, **attrs):
        return text

    def list_item(self, text):
        return f"- {text.rstrip()}\n\n"

    def thematic_break(self):
        return '---\n'


class TelegramRichRenderer(mistune.HTMLRenderer):
    def __init__(self, *args, **kwargs):
        super().__init__()
        self.media_count = 0

    def render_media_block(self, url, caption=""):
        parsed = parse_embed_url(url)

        if not parsed:
            return None

        path = parsed.path.lower()
        safe_url = self.safe_url(url)

        if path.endswith(RICH_PHOTO_EXTENSIONS):
            tag = f'<img src="{safe_url}"/>'
        elif path.endswith(RICH_VIDEO_EXTENSIONS):
            tag = f'<video src="{safe_url}"></video>'
        else:
            return None

        if self.media_count >= RICH_MEDIA_LIMIT:
            if caption:
                return f'<a href="{safe_url}">🏞 «{caption}»</a>'
            return f'<a href="{safe_url}">🏞🔗</a>'

        self.media_count += 1

        if caption:
            media_html = f"<figure>{tag}<figcaption>{caption}</figcaption></figure>"
        else:
            media_html = tag

        return f"{MEDIA_BLOCK_START}{media_html}{MEDIA_BLOCK_END}"

    def link(self, text, url, title=None):
        if html.unescape(text or "") == url:
            media_block = self.render_media_block(url)

            if media_block:
                return media_block

        text, _ = split_title_and_css_classes(text or "")
        return super().link(text, url, title)

    def image(self, text, url, title=None):
        caption, _ = split_title_and_css_classes(html.escape(title) if title else (text or ""))
        media_block = self.render_media_block(url, caption=caption)

        if media_block:
            return media_block

        safe = self.safe_url(url)
        plain_caption = striptags(caption)

        if plain_caption:
            return f'<a href="{safe}">🏞 «{plain_caption}»</a>'

        return f'<a href="{safe}">🏞🔗</a>'

    def paragraph(self, text):
        if MEDIA_BLOCK_START not in text:
            return f"<p>{text.replace(chr(10), '<br>')}</p>\n"

        parts = []
        cursor = 0

        for match in MEDIA_BLOCK_RE.finditer(text):
            before = text[cursor:match.start()].strip()

            if before:
                parts.append(f"<p>{before.replace(chr(10), '<br>')}</p>\n")

            parts.append(f"{match.group(1)}\n")
            cursor = match.end()

        after = text[cursor:].strip()

        if after:
            parts.append(f"<p>{after.replace(chr(10), '<br>')}</p>\n")

        return "".join(parts)

    def strikethrough(self, text):
        return f"<s>{text}</s>"

    def block_spoiler(self, text, title=""):
        summary = html.escape(title) or "Спойлер"
        return f"<details><summary>{summary}</summary>{text}</details>\n"

    def inline_spoiler(self, text):
        return f"<tg-spoiler>{text}</tg-spoiler>"

    def clicker_item(self, text, checked=False):
        checked_attr = " checked" if checked else ""
        return f'<li><input type="checkbox"{checked_attr}>{text}</li>\n'

    def table_cell(self, text, align=None, head=False):
        if MEDIA_BLOCK_START in text:
            def replace_media(match):
                src_match = MEDIA_SRC_RE.search(match.group(1))
                if src_match:
                    return f'<a href="{src_match.group(1)}">🏞🔗</a>'
                return ""

            text = MEDIA_BLOCK_RE.sub(replace_media, text)

        tag = "th" if head else "td"
        align_attr = f' align="{html.escape(align)}"' if align else ""
        return f"<{tag}{align_attr}>{text}</{tag}>\n"
