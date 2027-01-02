from django import template
from django.core.cache import cache
from django.db.models import Window
from django.db.models.functions import RowNumber

from common.data.countries import COUNTRY_FLAGS
from map.models import Geo
from tags.models import Tag

register = template.Library()


@register.simple_tag()
def user_tag_images(user):
    tags = user.tags.filter(tag__group=Tag.GROUP_HOBBIES)[:5]
    return " ".join([str(t.name.split(" ", 1)[0]) for t in tags])


@register.inclusion_tag("users/widgets/profile_location.html")
def profile_location(form, onboarding=False):
    cache_key = "profile_cities_top_200"
    cities = cache.get(cache_key)

    if cities is None:
        cities = {}
        unique_cities = Geo.objects.filter(country__in=COUNTRY_FLAGS).exclude(city="").order_by(
            "country", "city", "-population", "id",
        ).distinct("country", "city").values("id")
        locations = Geo.objects.filter(id__in=unique_cities).alias(
            rank=Window(RowNumber(), partition_by="country", order_by=["-population", "city"]),
        ).filter(rank__lte=200).order_by("country", "-population", "city").values_list(
            "country", "city", "longitude", "latitude",
        )

        for country, city, longitude, latitude in locations:
            cities.setdefault(country, {})[city] = (longitude, latitude)

        cache.set(cache_key, cities, timeout=24 * 60 * 60)

    user = form.instance
    geo = user.geo or {}
    default_pin = None

    if geo.get("longitude") is not None and geo.get("latitude") is not None:
        default_pin = {
            "country": user.country,
            "city": user.city,
            "coordinates": [geo["longitude"], geo["latitude"]],
            "manual": bool(
                form.errors and all(form.cleaned_data.get(key) is not None for key in ("latitude", "longitude"))
            ),
        }

    return {
        "form": form,
        "cities": cities,
        "country_flags": COUNTRY_FLAGS,
        "onboarding": onboarding,
        "default_pin": default_pin,
    }
