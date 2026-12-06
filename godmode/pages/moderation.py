from django.template.loader import render_to_string

from posts.models.post import Post


def moderation(request, admin_page):
    posts = Post.objects.filter(moderation_status=Post.MODERATION_PENDING).exclude(
        type=Post.TYPE_INTRO,
    ).order_by("created_at")
    return render_to_string("godmode/pages/moderation.html", {"posts": posts}, request=request)
