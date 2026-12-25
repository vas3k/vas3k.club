from base64 import urlsafe_b64encode

from django import template
from django.conf import settings
from django.template import loader
from django.template.defaultfilters import truncatechars, truncatechars_html
from django.urls import reverse
from django.utils.html import escape, strip_tags
from django.utils.safestring import mark_safe

from common.embeds import CUSTOM_ICONS, parse_embed_url, parse_favicon_url, parse_youtube_url, parse_social_url
from common.markdown.markdown import markdown_text, markdown_plain, markdown_tg, markdown_tg_rich
from posts.helpers import extract_any_image
from posts.models.post import Post

register = template.Library()


@register.simple_tag(takes_context=True)
def css_classes(context, post):
    if not post:
        return ""

    classes = [f"feed-post-{post.type}"]
    me = context.get("me")

    if me and hasattr(post, "unread_comments") and post.unread_comments:
        classes += ["feed-post-is-new"]

    if post.can_view_post_moderation(me):
        if post.is_draft:
            classes.append("feed-draft")

        if post.is_waiting_for_moderation or post.moderation_status == Post.MODERATION_REJECTED:
            classes.append(f"feed-moderation-{post.moderation_status}")

    return " ".join(classes)


@register.simple_tag(takes_context=True)
def render_post(context, post):
    if post.type == Post.TYPE_WEEKLY_DIGEST:
        # never render digests again to preserve their original state
        return post.html

    if not post.html or settings.DEBUG:
        new_html = markdown_text(post.text, uniq_id=post.id)
        if new_html != post.html:
            # to not flood into history
            post.html = new_html
            post.save(update_fields=["html", "updated_at"])

    return mark_safe(post.html or "")


@register.simple_tag(takes_context=True)
def render_plain(context, post, truncate=None):
    result = strip_tags(markdown_plain(post.text))
    if truncate:
        result = truncatechars(result, truncate)
    return result


@register.simple_tag()
def render_tg(text, truncate=None):
    result = mark_safe(markdown_tg(text))
    if truncate:
        # HACK: `truncatechars_html` ignores HTML tag length, but Telegram counts it
        # ensure the total length (including tags) stays within Telegram's limit
        desired_length = truncate
        attempt = 0
        max_attempts = 30
        while len(result) > int(desired_length):
            attempt += 1
            if attempt > max_attempts:
                return result  # just to make sure we won't hang in an endless loop
            result = truncatechars_html(result, truncate)
            truncate -= 100

    if "\n" in result:
        # ensure visual separation from previous block when rendered multiline comments
        result = mark_safe("\n" + result)

    return result


@register.simple_tag()
def render_tg_rich(text, more_url="", truncate=30000):
    result = markdown_tg_rich(text)

    if truncate and len(result) > int(truncate):
        desired_length = int(truncate)
        current_limit = desired_length
        attempt = 0
        max_attempts = 30

        while len(result) > desired_length and current_limit > 0:
            attempt += 1

            if attempt > max_attempts:
                break

            result = truncatechars_html(result, current_limit)
            current_limit -= 500

        if more_url:
            result = f'{result}\n<p>Весь текст не уместился, <a href="{more_url}">продолжение в клубе</a></p>'
        else:
            result = f"{result}\n<p>Весь текст не уместился</p>"

    return mark_safe(result)


@register.simple_tag()
def feed_ordering_url(room, label_code, post_type, ordering_type):
    if room:
        return reverse("feed_room_ordering", args=[room.slug, ordering_type])
    elif label_code:
        return reverse("feed_label_ordering", args=[label_code, ordering_type])
    else:
        return reverse("feed_ordering", args=[post_type, ordering_type])


@register.simple_tag()
def link_icon(post):
    url = parse_embed_url(post.url)
    domain = url.hostname if url else ""

    for host, icon in CUSTOM_ICONS.items():
        if domain == host or domain.endswith("." + host):
            return mark_safe(f"""<span class="link-favicon">{icon}</span>""")

    if parse_favicon_url(post.image):
        return mark_safe(f'<img class="link-favicon" src="{escape(post.image)}" alt="🔗">')

    return mark_safe('<span class="link-favicon">🔗</span>')


@register.simple_tag()
def link_summary(post):
    if not post.url:
        return ""

    embed = ""

    player = parse_youtube_url(post.url) or parse_social_url(post.url)

    if player:
        embed = loader.get_template("posts/embeds/iframe.html").render(player)

    summary_template = loader.get_template("posts/embeds/summary.html")
    return summary_template.render({
        "post": post,
        "embed": mark_safe(embed)
    })


@register.filter
def can_view_post_moderation(user, post):
    return post.can_view_post_moderation(user)


@register.filter
def can_upvote_post(user, post):
    return bool(user and user.is_active_membership and user != post.author and user.slug not in post.coauthors)


@register.filter
def can_upvote_comment(user, comment):
    return bool(user and user.is_active_membership and user != comment.author)


@register.filter
def any_image(post):
    return extract_any_image(post) or settings.OG_IMAGE_DEFAULT


@register.simple_tag()
def og_image(post):
    if not settings.OG_IMAGE_GENERATOR_URL:
        return any_image(post)

    path = reverse("show_post_og", args=[post.type, post.slug])
    url = f"{settings.APP_HOST.rstrip('/')}{path}"
    encoded_url = urlsafe_b64encode(url.encode()).decode("ascii").rstrip("=")
    return f"{settings.OG_IMAGE_GENERATOR_URL.rstrip('/')}/{encoded_url}"


@register.filter
def human_readable_timezone(timezone):
    return dict(settings.SUPPORTED_TIME_ZONES).get(timezone)
