from bs4 import BeautifulSoup
from django.contrib.syndication.views import Feed
from django.utils.html import escape
from django.utils.text import Truncator

from common.markdown.markdown import markdown_email
from posts.models.post import Post


class NewPostsRss(Feed):
    title = "Вастрик.Клуб: Новые посты"
    link = "/posts.rss"
    description = ""
    limit = 20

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
        if item.is_public and item.type == Post.TYPE_WEEKLY_DIGEST:
            digest = BeautifulSoup(item.text, "html.parser")
            body = digest.body or digest
            return escape(" ".join(body.stripped_strings)[:5000])

        if item.is_public:
            return Truncator(markdown_email(item.text)).chars(5000, truncate="", html=True)

        return "Эта страница доступна только участникам Клуба. Войди в Клуб, чтобы прочитать её."

    def item_pubdate(self, item):
        return item.published_at

    def item_author_name(self, item):
        return item.author.slug
