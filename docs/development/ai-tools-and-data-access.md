# AI callers and data access

## Entry points

The Club assistant answers Telegram questions. `ai/moderation.py` supplies context for moderator review. The `send_best_post` command ranks announcement candidates. Each caller owns its audience, prompt and permitted inputs. Shared provider calls use `create_response` in `ai/openai.py`. Pass `text_format` for structured output.

## Assistant flow

`bot/handlers/llm.py` checks the sender, private or recognized Club chat, active Club membership and request limits in both private and group chats. It passes the message and available reply context to `ask_assistant` in a worker thread. The thread closes its Django connections. The handler renders the answer with `markdown_tg`.

`ai/assistant.py` supplies tool schemas, dispatches requested calls through `run_assistant_tool` and feeds results into the next model turn. Preserve argument validation, duplicate detection and limits on rounds, time, calls and bytes. `ai/rate_limiter.py` checks per-user daily and global hourly and daily counts. Limits live in `ai/config.py`.

## Add a read tool

- Register the same name in `TOOLS_MAP` and `TOOLS_DESCRIPTION` in `ai/tools.py`. Match schema fields to the callable and the bounds accepted by `parse_tool_arguments`.
- Implement a specific lookup with the existing ORM and search helpers. Keep SQL, arbitrary model or field selection, shell access and mutations outside the assistant’s capabilities.
- Apply visibility before shaping results. Reuse `ai_search_results` and the eligibility checks in `read_user`. Select output fields through `ai/helpers.py` and paginate long reads. Keep moderation context and private account data out of chat results.
- Treat retrieved text as member content. Access decisions belong to the handler and tool. Verify denied callers, malformed requests, duplicate calls and bounded output with mocked provider responses.
