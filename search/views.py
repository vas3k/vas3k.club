from django.conf import settings
from django.shortcuts import render, redirect

from authn.decorators.auth import require_auth
from common.pagination import paginate
from search.models import SearchIndex

ALLOWED_TYPES = {"post", "comment", "user"}
ALLOWED_ORDERING = {"-rank", "-upvotes", "-created_at", "created_at"}


@require_auth
def search(request):
    query = request.GET.get("q")
    if not query:
        return redirect("index")

    content_type = request.GET.get("type")

    if content_type not in ALLOWED_TYPES:
        content_type = None

    results = SearchIndex.search(query, match_names=content_type in (None, SearchIndex.TYPE_USER)).select_related(
        "post__author", "comment__author", "comment__post", "user"
    )

    if content_type:
        results = results.filter(type=content_type)

    # hack: exclude intros from posts page
    if content_type == "post":
        results = results.exclude(post__type="intro")

    # exclude all deleted comments
    results = results.exclude(comment__isnull=False, comment__is_deleted=True)

    # ordering
    ordering = request.GET.get("ordering")
    if ordering not in ALLOWED_ORDERING:
        ordering = "-rank"

    results = results.order_by(ordering, "id")

    return render(request, "search.html", {
        "type": content_type,
        "ordering": ordering,
        "query": query,
        "results": paginate(request, results, page_size=settings.SEARCH_PAGE_SIZE),
    })
