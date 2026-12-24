import mistune
from mistune.plugins.table import NP_TABLE_PATTERN, TABLE_PATTERN, parse_nptable, parse_table

from common.markdown.club_renderer import ClubRenderer
from common.markdown.email_renderer import EmailRenderer
from common.markdown.plain_renderer import PlainRenderer
from common.markdown.telegram_renderer import TelegramRenderer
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


def markdown_text(text, renderer=ClubRenderer, uniq_id=None, disable_mentions=False):
    tables = markdown_tables if issubclass(renderer, (PlainRenderer, TelegramRenderer)) else "table"
    markdown = mistune.create_markdown(
        escape=True,
        renderer=renderer(
            uniq_id=uniq_id,
            disable_mentions=disable_mentions
        ),
        plugins=["strikethrough", "url", tables, clicker, columns]
    )
    return (markdown(text) or "").strip()


def markdown_plain(text):
    return markdown_text(text, renderer=PlainRenderer)


def markdown_tg(text):
    return markdown_text(text, renderer=TelegramRenderer)


def markdown_email(text):
    return markdown_text(text, renderer=EmailRenderer)
