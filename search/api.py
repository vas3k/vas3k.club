from django.conf import settings
from django.db.models import Exists, OuterRef
from django.views.decorators.http import require_http_methods

from authn.decorators.api import api
from club.exceptions import ApiBadRequest
from common.pagination import paginate
from posts.models.post import Post
from search.helpers import user_name_match
from search.models import SearchIndex
from search.views import ALLOWED_ORDERING, ALLOWED_TYPES
from tags.models import Tag
from users.models.friends import Friend
from users.models.user import User

MIN_PREFIX_LENGTH = 3
MAX_PREFIX_LENGTH = 15
MAX_RESULTS = 25


@api(require_auth=True)
@require_http_methods(["GET"])
def api_search(request, content_type=None):
    query = (request.GET.get("q") or "").strip()
    if not query:
        raise ApiBadRequest(title="Пустой запрос", message="Передайте параметр q")

    content_type = content_type or request.GET.get("type")

    if content_type not in ALLOWED_TYPES:
        content_type = None

    results = SearchIndex.search(query, match_names=content_type in (None, SearchIndex.TYPE_USER)).select_related(
        "post__author", "comment__author", "comment__post", "user"
    )

    if content_type:
        results = results.filter(type=content_type)

    # hack: exclude intros from posts page
    if content_type == SearchIndex.TYPE_POST:
        results = results.exclude(post__type=Post.TYPE_INTRO)

    results = results.exclude(comment__isnull=False, comment__is_deleted=True)
    results = results.exclude(post__visibility=Post.VISIBILITY_DRAFT).exclude(post__deleted_at__isnull=False)

    ordering = request.GET.get("ordering")
    if ordering not in ALLOWED_ORDERING:
        ordering = "-rank"

    results = results.order_by(ordering, "id")
    page = paginate(request, results, page_size=settings.SEARCH_PAGE_SIZE)

    items = []
    for result in page:
        if result.type == SearchIndex.TYPE_POST and result.post:
            items.append({
                "type": SearchIndex.TYPE_POST,
                "post": result.post.to_dict(including_private=bool(request.me)),
            })
        elif result.type == SearchIndex.TYPE_COMMENT and result.comment:
            items.append({
                "type": SearchIndex.TYPE_COMMENT,
                "comment": result.comment.to_dict(),
            })
        elif result.type == SearchIndex.TYPE_USER and result.user:
            items.append({
                "type": SearchIndex.TYPE_USER,
                "user": result.user.to_dict(),
            })

    return {
        "query": query,
        "type": content_type,
        "ordering": ordering,
        "page": page.number,
        "pages": page.paginator.num_pages,
        "results": items,
    }


@api(require_auth=True)
@require_http_methods(["GET"])
def api_search_users(request):
    prefix = request.GET.get("prefix", "")
    query = request.GET.get("q", "").strip().removeprefix("@").strip()
    users = User.registered_members()

    if prefix and MIN_PREFIX_LENGTH <= len(prefix) < MAX_PREFIX_LENGTH:
        users = users.filter(slug__istartswith=prefix).order_by("-last_activity_at")
    elif not prefix and 2 <= len(query) <= 128:
        matches, rank = user_name_match(query)
        friend = Friend.user_friends(request.me).filter(user_to_id=OuterRef("id"))
        users = users.filter(matches, deleted_at__isnull=True).order_by(
            rank.desc(), Exists(friend).desc(), "-last_activity_at", "slug"
        )
    else:
        return {"users": []}

    results = list(users.values("slug", "full_name", "avatar")[:MAX_RESULTS])
    for user in results:
        user["avatar"] = user["avatar"] or settings.DEFAULT_AVATAR

    return {"users": results}


@api(require_auth=True)
@require_http_methods(["GET"])
def api_search_tags(request):
    tags = Tag.objects.filter(is_visible=True)

    group = request.GET.get("group")
    if group:
        tags = tags.filter(group=group)

    prefix = request.GET.get("prefix")

    if prefix:
        if len(prefix) < MIN_PREFIX_LENGTH or len(prefix) > MAX_PREFIX_LENGTH:
            return {
                "tags": []
            }

        tags = tags.filter(name__icontains=prefix)

    return {
        "tags": [
            tag.to_dict() for tag in tags
        ]
    }
