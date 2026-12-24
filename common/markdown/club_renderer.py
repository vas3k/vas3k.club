import html
import mistune
from mistune.util import striptags
from urllib.parse import unquote

from slugify import slugify
from django.template.loader import render_to_string

from common.embeds import parse_image_url, parse_video_url, parse_tweet_url, parse_youtube_url, parse_social_url

from common.markdown.common import split_title_and_css_classes, normalize_url
from common.regexp import USERNAME_RE


class ClubRenderer(mistune.HTMLRenderer):
    def __init__(self, uniq_id=None, disable_mentions=False):
        super().__init__()
        self.uniq_id = uniq_id
        self.disable_mentions = disable_mentions

    def text(self, text):
        text = html.escape(text)
        if not self.disable_mentions:
            text = USERNAME_RE.sub(r' <a href="/user/\1/">@\1</a>', text)
        return text

    def paragraph(self, text):
        text = text.replace("\n", "<br>\n")  # Mistune 2.0 broke newlines, let's hack it =/
        return f"<p>{text}</p>\n"

    def block_spoiler(self, text, title=""):
        title = html.escape(title) or "Спойлер"
        return f'<details class="spoiler"><summary>{title}</summary><div>{text}</div></details>\n'

    def inline_spoiler(self, text):
        return f'<span class="spoiler" tabindex="0">{text}</span>'

    def columns(self, text, count):
        return f'<div class="text-columns text-columns-{count}">{text}</div>\n'

    def column(self, text):
        return f"<div>{text}</div>"

    def heading(self, text, level, **attrs):
        tag = f"h{level}"
        anchor = slugify(text[:24])
        return f"<{tag} id=\"{anchor}\"><a href=\"#{anchor}\">{text}</a></{tag}>\n"

    def link(self, text, url, title=None):
        if html.unescape(text or "") == url:
            # it's a pure link (without link tag) and we can try to parse it
            embed = self.embed(url, text or "", title or "")
            if embed:
                return embed

        link = normalize_url(url)
        text, css_classes = split_title_and_css_classes(text or "")

        if text is None:
            text = link

        # here's some magic of unescape->unquote->escape
        # to fix cyrillic (and other non-latin) wikipedia URLs
        return (f'<a class="{' '.join(css_classes)}" '
                f'href="{self.safe_url(link)}">{html.escape(unquote(html.unescape(text or link)))}</a>')

    def image(self, text, url, title=None):
        # text is the alt rendered to safe HTML by mistune: embeds show it as caption and strip it for plain alt
        embed = self.embed(url, text, title)
        if embed:
            return embed

        # users can try to "hack" our parser by using non-image urls
        # so, if its not an image or video, display it as a link to avoid auto-loading
        return f'<a href="{self.safe_url(url)}">{html.escape(url)}</a>'

    def embed(self, url, text="", title=None):
        if parse_image_url(url):
            return self.simple_image(url, text, title)

        if parse_youtube_url(url):
            return self.youtube(url, text, title)

        social = parse_social_url(url)

        if social:
            return self.social(url, social, text, title)

        if parse_video_url(url):
            return self.video(url, text, title)

        if parse_tweet_url(url):
            return self.tweet(url, text, title)

        return None

    def simple_image(self, url, text="", title=None):
        caption, css_classes = split_title_and_css_classes(html.escape(title) if title else text)
        alt = html.escape(html.unescape(striptags(caption)))
        image_tag = f'<img src="{html.escape(url)}" alt="{alt}">'
        caption = f"<figcaption>{caption}</figcaption>" if caption else ""
        return f'<figure class="{' '.join(css_classes)}">{image_tag}{caption}</figure>'

    def youtube(self, url, text="", title=None):
        return self.social(url, parse_youtube_url(url), text, title)

    def social(self, url, data, text="", title=None):
        embed = render_to_string("posts/embeds/iframe.html", data).strip()
        caption = f"<figcaption>{html.escape(title)}</figcaption>" if title else ""
        return f"<figure>{embed}{caption}</figure>"

    def video(self, url, text="", title=None):
        caption, css_classes = split_title_and_css_classes(html.escape(title) if title else text)
        fallback = html.escape(html.unescape(striptags(text)))
        video_tag = (
            f'<video src="{html.escape(url)}" controls playsinline>{fallback}</video>'
        )
        caption = f"<figcaption>{caption}</figcaption>" if caption else ""
        return f'<figure class="{' '.join(css_classes)}">{video_tag}{caption}</figure>'

    def tweet(self, url, text="", title=None):
        tweet = parse_tweet_url(url)
        twitter_tag = f'<blockquote class="twitter-tweet" tw-align-center>' \
                      f'<a href="{html.escape(tweet["url"])}"></a></blockquote><br>' \
                      f'<a href="{html.escape(url)}" target="_blank">{html.escape(url)}</a>'
        return twitter_tag
