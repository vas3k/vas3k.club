from bs4 import BeautifulSoup
from django.contrib.syndication.views import Feed
from django.utils.decorators import method_decorator
from django.utils.html import escape
from django.utils.text import Truncator
from django.views.decorators.cache import never_cache
from django.views.decorators.vary import vary_on_cookie

from authn.helpers import get_access_denied_reason
from common.markdown.markdown import markdown_email
from posts.models.post import Post


class NewPostsRss(Feed):
    title = "Вастрик.Клуб: Новые посты"
    link = "/posts.rss"
    description = ""
    limit = 20

    reader = None

    @classmethod
    @method_decorator([never_cache, vary_on_cookie])
    def view(cls, request, **kwargs):
        feed = cls()
        feed.reader = request.me
        return feed(request, **kwargs)

    def items(self):
        return Post.visible_objects()\
           .filter(moderation_status=Post.MODERATION_APPROVED)\
           .exclude(type=Post.TYPE_INTRO)\
           .exclude(type=Post.TYPE_REQUEST)\
           .order_by("-published_at", "-created_at")[:self.limit]

    def item_title(self, item):
        title = item.title
        if item.prefix:
            title = f"{item.prefix} " + title
        if not item.is_public:
            title += " 🔒"
        return title

    def item_description(self, item):
        if item.type == Post.TYPE_WEEKLY_DIGEST:
            if not item.can_view(self.reader):
                return ""

            if item.is_public or (self.reader and not get_access_denied_reason(self.reader)):
                source = item.text
            else:
                source = (item.metadata or {}).get("og_description")

            if not isinstance(source, str) or not source:
                return ""

            digest = BeautifulSoup(source, "html.parser")

            for tag in digest.find_all(["head", "title", "style", "script", "template"]):
                tag.decompose()

            body = digest.body or digest

            for cell in body.find_all(["td", "th"]):
                cell.insert_after(" ")

            blocks = body.find_all([
                "p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "table",
            ])

            for block in blocks:
                block.insert_before("\u2029")
                block.insert_after("\u2029")

            paragraphs = body.get_text().split("\u2029") if blocks else body.get_text().splitlines()
            lines = (" ".join(line.split()) for line in paragraphs)
            return escape("\n\n".join(line for line in lines if line)[:5000])

        if item.is_public:
            return Truncator(markdown_email(item.text)).chars(5000, truncate="", html=True)

        return "Эта страница доступна только участникам Клуба. Войди в Клуб, чтобы прочитать её."

    def item_pubdate(self, item):
        return item.published_at

    def item_author_name(self, item):
        return item.author.slug
