from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from authn.cache import clear_auth_token_cache
from authn.decorators.auth import require_auth
from authn.helpers import is_safe_url
from authn.models.session import Session


def csrf_failure(request, reason=""):
    message = "Обновите страницу и повторите действие."
    preferred = request.get_preferred_type(["text/html", "application/json"])

    if request.path.endswith(".json") or preferred == "application/json":
        return JsonResponse({"error": {"code": "csrf", "message": message}}, status=403)

    return render(request, "error.html", {
        "title": "Не удалось подтвердить запрос",
        "message": "Вернитесь назад. Если вы вводили текст, скопируйте его перед обновлением страницы. " + message,
    }, status=403)


def join(request):
    if request.me:
        return redirect("profile", request.me.slug)

    return render(request, "auth/join.html")


def login(request):
    if request.me:
        goto = request.GET.get("goto")

        if is_safe_url(goto):
            return redirect(goto)

        return redirect("profile", request.me.slug)

    return render(request, "auth/login.html", {
        "goto": request.GET.get("goto"),
        "email": request.GET.get("email"),
    })


@require_auth
@require_http_methods(["POST"])
def logout(request):
    token = request.COOKIES.get("token")
    Session.objects.filter(token=token).delete()
    clear_auth_token_cache(token)
    return redirect("index")
