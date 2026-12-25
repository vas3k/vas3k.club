from django.core.management import CommandError, call_command
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_http_methods

from authn.decorators.api import api
from badges.models import UserBadge
from club.exceptions import ApiAccessDenied, ApiException
from search.models import SearchIndex
from tags.models import Tag, UserTag
from users.models.achievements import UserAchievement
from users.models.friends import Friend
from users.models.user import User
from users.wrapped import wrapped_report


def api_profile_user(request, user_slug):
    if user_slug == "me" and request.me:
        user_slug = request.me.slug

    user = get_object_or_404(User, slug=user_slug)

    if (
        request.me.moderation_status != User.MODERATION_STATUS_APPROVED and request.me.id != user.id
    ):
        raise ApiAccessDenied(
            title="Non-approved users can only access their own profiles"
        )

    return user


@api(require_auth=True)
@require_http_methods(["GET"])
def api_profile(request, user_slug):
    user = api_profile_user(request, user_slug)
    scopes = request.oauth_token.get_scopes() if request.oauth_token else []
    return {"user": user.to_dict(include_private="contact" in scopes)}


@api(require_auth=True)
@require_http_methods(["POST"])
def api_users(request):
    if not request.me.is_member:
        raise ApiAccessDenied()

    slugs = request.POST.getlist("slugs")
    if len(slugs) > 300:
        raise ApiException(code="too-many-slugs", title="Можно запросить не больше 300 участников за раз")

    users = User.registered_members().filter(slug__in=slugs, deleted_at__isnull=True)
    return {"users": [user.to_dict(compact=True) for user in users]}


@api(require_auth=True)
def api_profile_badge(request, user_slug):
    user = api_profile_user(request, user_slug)
    return render(request, "users/badge.html", {"user": user})


@api(require_auth=True)
@require_http_methods(["GET"])
def api_profile_tags(request, user_slug):
    user = api_profile_user(request, user_slug)

    allowed_groups = {"club", "tech", "hobbies", "personal", "collectible", "other"}

    user_tags = UserTag.objects.filter(user=user).select_related("tag")

    grouped_tags = {}
    for ut in user_tags:
        group = ut.tag.group
        if group in allowed_groups:
            grouped_tags.setdefault(group, []).append({
                "code": ut.tag.code,
                "name": ut.tag.name,
            })

    return {"tags": grouped_tags}


@api(require_auth=True)
@require_http_methods(["GET"])
def api_profile_achievements(request, user_slug):
    user = api_profile_user(request, user_slug)
    user_achievements = UserAchievement.objects.filter(user=user).select_related("achievement")
    return {"user_achievements": [ua.to_dict() for ua in user_achievements]}


@api(require_auth=True)
@require_http_methods(["GET"])
def api_profile_badges(request, user_slug):
    user = api_profile_user(request, user_slug)
    user_badges = UserBadge.objects.filter(to_user=user).select_related("badge", "from_user")
    return {"user_badges": [ub.to_dict() for ub in user_badges]}


@api(require_auth=True)
@require_http_methods(["GET"])
def api_profile_by_telegram_id(request, telegram_id):
    try:
        user = get_object_or_404(User, telegram_id=telegram_id)
    except User.MultipleObjectsReturned:
        same_telegram = list(User.objects.filter(telegram_id=telegram_id))
        same_telegram.sort(
            key=lambda user: user.moderation_status != User.MODERATION_STATUS_APPROVED,
        )
        user = same_telegram[0]

    return {"user": user.to_dict()}


@api(require_auth=True)
@require_http_methods(["GET", "POST", "DELETE"])
def api_friend(request, user_slug):
    user_to = get_object_or_404(User, slug=user_slug)

    if request.me == user_to:
        raise ApiException(title="You can't add yourself as a friend")

    if request.method == "POST":
        Friend.add_friend(user_from=request.me, user_to=user_to)
    elif request.method == "DELETE":
        Friend.delete_friend(user_from=request.me, user_to=user_to)

    friend = Friend.user_friends(request.me).filter(user_to=user_to).first()

    return {
        "status": "created" if friend else "deleted",
        "is_friend": friend is not None,
        "friend": friend.to_dict() if friend else None,
    }


@api(require_auth=True)
@require_http_methods(["GET", "POST", "DELETE"])
def toggle_tag(request, tag_code):
    tag = get_object_or_404(Tag, code=tag_code)

    if request.method == "POST":
        UserTag.objects.get_or_create(user=request.me, tag=tag, defaults={"name": tag.name})
    elif request.method == "DELETE":
        UserTag.objects.filter(user=request.me, tag=tag).delete()

    if request.method != "GET":
        SearchIndex.update_user_tags(request.me)

    is_active = UserTag.objects.filter(user=request.me, tag=tag).exists()

    return {
        "status": "created" if is_active else "deleted",
        "is_active": is_active,
        "tag": {"code": tag.code, "name": tag.name, "color": tag.color},
    }


@api(require_auth=True)
@require_http_methods(["GET"])
def api_wrapped(request):
    if request.me.deleted_at:
        raise ApiAccessDenied()

    if request.oauth_token:
        if request.oauth_token.token_type.lower() != "bearer":
            raise ApiAccessDenied(title="A user OAuth access token is required")
    elif not request.COOKIES.get("token"):
        # Club middleware also accepts session tokens in the URL.
        raise ApiAccessDenied(title="A Club session cookie or user OAuth access token is required")

    headers = {"Cache-Control": "private, no-store"}

    try:
        report = wrapped_report(request.me)

        if report is None:
            call_command("warm_wrapped", background=True)
            return JsonResponse({"status": "pending"}, status=202, headers={**headers, "Retry-After": "6"})
    except (CommandError, OSError, ValueError, KeyError, TypeError):
        return JsonResponse({"error": {"code": "wrapped_unavailable"}}, status=503, headers=headers)

    return JsonResponse(report, headers=headers)
