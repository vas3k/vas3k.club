from django_q.tasks import async_task

from club.exceptions import AccessDenied, NotFound, RateLimitException
from comments.models import Comment
from comments.rate_limits import is_comment_rate_limit_exceeded
from notifications.telegram.comments import notify_on_comment_created
from posts.models.linked import LinkedPost
from posts.models.views import PostView
from search.models import SearchIndex


def publish_comment(comment):
    if not comment.post.is_commentable and not comment.author.is_moderator:
        raise AccessDenied(
            title="Комментарии к этому посту закрыты",
            message="🙅‍♀️ Пока ты писал, обсуждение закрыли. Скопируй текст, если он тебе дорог",
        )

    if comment.reply_to and comment.reply_to.is_deleted:
        raise NotFound(title="Нельзя ответить на удалённый комментарий")

    if comment.reply_to and comment.reply_to.post_id != comment.post_id:
        raise AccessDenied(title="Нельзя ответить на комментарий из другого поста")

    if is_comment_rate_limit_exceeded(comment.post, comment.author):
        raise RateLimitException(
            title="🙅‍♂️ Вы комментируете слишком часто",
            message="Кажется, вы достигли своего лимита на количество комментариев в день. "
                    "Пора притормозить и подумать действительно ли они того стоят...",
        )

    comment.save()

    # update the shitload of counters :)
    Comment.update_post_counters(comment.post)
    PostView.increment_unread_comments(comment)
    PostView.register_view(
        request=None,
        user=comment.author,
        post=comment.post,
    )
    SearchIndex.update_comment_index(comment)
    LinkedPost.create_links_from_text(comment.post, comment.text)

    # send all kind of notifications
    async_task(notify_on_comment_created, comment)

    return comment
