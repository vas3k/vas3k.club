import mistune
from mistune.plugins.table import NP_TABLE_PATTERN, TABLE_PATTERN, parse_nptable, parse_table

from common.markdown.club_renderer import ClubRenderer
from common.markdown.email_renderer import EmailRenderer
from common.markdown.plain_renderer import PlainRenderer
from common.markdown.telegram_renderer import (
    MEDIA_BLOCK_END,
    MEDIA_BLOCK_START,
    TelegramRenderer,
    TelegramRichRenderer,
)
from common.markdown.plugins.clicker import clicker
from common.markdown.plugins.columns import columns


def markdown_tables(md):
    """Use Mistune to find table boundaries, but keep the original Markdown as a single text token."""
    token_type = "block_text" if isinstance(md.renderer, PlainRenderer) else "text"

    def parse_source(block, match, state):
        parse = parse_table if match.lastgroup == "table" else parse_nptable
        end = parse(block, match, state)

        if end and state.last_token()["type"] == "table":
            state.tokens[-1] = {"type": token_type, "raw": state.src[match.start():end] + "\n"}

        return end

    md.block.register("table", TABLE_PATTERN, parse_source, before="paragraph")
    md.block.register("nptable", NP_TABLE_PATTERN, parse_source, before="paragraph")


def spoiler_titles(md, state):
    for token in state.tokens:
        if token["type"] != "block_spoiler" or not token["children"]:
            continue

        first = token["children"][0]

        if first.get("style") == "atx" and first["attrs"]["level"] == 1:
            token["attrs"] = {"title": first["text"]}
            token["children"].pop(0)


def markdown_text(text, renderer=ClubRenderer, uniq_id=None, disable_mentions=False):
    tables = markdown_tables if issubclass(renderer, (PlainRenderer, TelegramRenderer)) else "table"
    markdown = mistune.create_markdown(
        escape=True,
        renderer=renderer(
            uniq_id=uniq_id,
            disable_mentions=disable_mentions
        ),
        plugins=["strikethrough", "url", "spoiler", tables, clicker, columns]
    )

    # Mistune otherwise treats a line starting with >!text!< as a block spoiler.
    markdown.block.specification["block_quote"] = r"^(?! {0,3}>!.+?!<)" + markdown.block.specification["block_quote"]

    if renderer in (ClubRenderer, TelegramRichRenderer):
        markdown.before_render_hooks.append(spoiler_titles)
    else:
        markdown.renderer.block_spoiler = markdown.renderer.inline_spoiler = lambda content: content

    if renderer is TelegramRichRenderer:
        markdown.renderer.register("clicker_item", markdown.renderer.clicker_item)
        markdown.renderer.register("table_cell", markdown.renderer.table_cell)

    rendered = (markdown(text) or "").strip()

    if renderer is TelegramRichRenderer:
        rendered = rendered.replace(MEDIA_BLOCK_START, "").replace(MEDIA_BLOCK_END, "")

    return rendered


def markdown_plain(text):
    return markdown_text(text, renderer=PlainRenderer)


def markdown_tg(text):
    return markdown_text(text, renderer=TelegramRenderer)


def markdown_tg_rich(text):
    return markdown_text(text, renderer=TelegramRichRenderer)


def markdown_email(text):
    return markdown_text(text, renderer=EmailRenderer)
