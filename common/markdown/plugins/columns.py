import re

from common.markdown.club_renderer import ClubRenderer


COLUMN_MARKER = re.compile(r"^ {0,3}([{]{2,3}|[}]{2,3})[ \t]*$", re.MULTILINE)


def columns(md):
    def parse_columns(block, match, state):
        count = len(match.group().strip())
        end = COLUMN_MARKER.search(state.src, match.end())

        if not end or end.group(1) != "}" * count:
            return

        lines = [line for line in state.src[match.end():end.start()].splitlines() if line.strip()]

        if not lines:
            return

        if type(md.renderer) is ClubRenderer:
            state.append_token({
                "type": "columns",
                "attrs": {"count": count},
                "children": [{"type": "column", "text": line} for line in lines],
            })
        else:
            for line in lines:
                state.append_token({"type": "paragraph", "text": line})

            state.append_token({"type": "blank_line"})

        return end.end() + 1

    md.block.register("columns", r"^ {0,3}[{]{2,3}[ \t]*\n", parse_columns)
