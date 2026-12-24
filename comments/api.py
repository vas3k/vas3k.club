from django.http import Http404
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.views.decorators.http import require_http_methods

from authn.decorators.api import api
from club.exceptions import ApiAccessDenied, ApiBadRequest
from comments.forms import BattleCommentForm, CommentForm, ReplyForm
from comments.helpers import publish_comment
from comments.models import Comment, CommentVote
from common.request import parse_ip_address, parse_useragent
from posts.models.post import Post
from posts.models.subscriptions import PostSubscription
from users.models.notes import UserNote


@api(require_auth=True)
@require_http_methods(["GET", "POST"])
def api_list_post_comments(request, post_type, post_slug):
    post = get_object_or_404(Post, slug=post_slug)

    if not post.can_view(request.me):
        raise Http404()

    if request.method == "POST":
        if request.oauth_token:
            raise ApiAccessDenied(message="🤖 Приложения могут только читать комментарии. Свой напиши на сайте")

        if "reply_to_id" in request.POST:
            ProperCommentForm = ReplyForm
            template = "comments/types/reply.html"
        elif post.type == Post.TYPE_BATTLE:
            ProperCommentForm = BattleCommentForm
            template = "comments/types/battle.html"
        else:
            ProperCommentForm = CommentForm
            template = "comments/types/normal.html"

        is_reply = ProperCommentForm is ReplyForm

        if ProperCommentForm is BattleCommentForm and not (request.POST.get("title") or "").strip():
            raise ApiBadRequest(
                title="Пустой заголовок",
                message="🤔 Заголовок пустой. Напиши коротко, о чём аргумент",
            )

        if not (request.POST.get("text") or "").strip():
            raise ApiBadRequest(
                title="Пустой ответ" if is_reply else "Пустой комментарий",
                message="🤔 Тут пусто. Напиши хоть что-нибудь",
            )

        form = ProperCommentForm(request.POST)
        if not form.is_valid():
            raise ApiBadRequest(
                title="Ответ не опубликован" if is_reply else "Комментарий не опубликован",
                message=" ".join(error for errors in form.errors.values() for error in errors),
            )

        comment = form.save(commit=False)
        comment.post = post
        comment.author = request.me
        comment.ipaddress = parse_ip_address(request)
        comment.useragent = parse_useragent(request)

        publish_comment(comment)
        request.me.update_last_activity()

        # subscribe to top level comments
        if form.cleaned_data.get("subscribe_to_post"):
            PostSubscription.subscribe(
                user=request.me,
                post=post,
                type=PostSubscription.TYPE_ALL_COMMENTS if post.author_id == request.me.id
                else PostSubscription.TYPE_TOP_LEVEL_ONLY
            )

        return {
            "comment": comment.to_dict(),
            "html": render_to_string(template, {
                "comment": comment,
                "reply_to": comment.reply_to if is_reply and comment.reply_to.reply_to_id else comment,
                "post": post,
                "user_notes": dict(
                    UserNote.objects.filter(user_from=request.me).values_list("user_to", "text")[:100]
                ),
            }, request=request),
        }

    comments = Comment.visible_objects().filter(post=post)

    return {
        "comments": [comment.to_dict() for comment in comments]
    }


@api(require_auth=True)
@require_http_methods(["GET", "POST", "DELETE"])
def toggle_comment_vote(request, comment_id):
    comment = get_object_or_404(Comment.objects.select_related("author", "post"), id=comment_id)

    if not comment.post.can_view(request.me):
        raise Http404()

    if request.method == "POST":
        CommentVote.upvote(user=request.me, comment=comment, request=request)
    elif request.method == "DELETE":
        CommentVote.retract_vote(request=request, user=request.me, comment=comment)

    vote = CommentVote.objects.filter(user=request.me, comment=comment).first()
    comment.refresh_from_db(fields=["upvotes"])

    return {
        "comment": {"upvotes": comment.upvotes},
        "is_voted": vote is not None,
        "upvoted_timestamp": int(vote.created_at.timestamp() * 1000) if vote else 0,
    }
