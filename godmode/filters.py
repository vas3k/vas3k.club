from django.core.exceptions import FieldError, ValidationError
from django.db import models
from django.db.models import Q

from club.exceptions import BadRequest


FILTER_OPERATORS = [
    {"value": "contains", "label": "содержит", "lookup": "icontains"},
    {"value": "starts_with", "label": "начинается с", "lookup": "istartswith"},
    {"value": "ends_with", "label": "заканчивается на", "lookup": "iendswith"},
    {"value": "=", "label": "=", "lookup": "icontains"},
    {"value": ">", "label": ">", "lookup": "gt"},
    {"value": "<", "label": "<", "lookup": "lt"},
]


def apply_filters(queryset, columns, filter_field, filter_operator, filter_value, sort_field, sort_direction):
    fields = {column.name: column.model_field for column in columns}

    if filter_field not in ("", "any") and filter_field not in fields:
        raise BadRequest(message="Нельзя фильтровать по этому полю.")

    if sort_field and sort_field not in fields:
        raise BadRequest(message="Нельзя сортировать по этому полю.")

    if filter_value and filter_field in ("", "any"):
        query = Q()

        for field in fields.values():
            if isinstance(field, (models.CharField, models.TextField, models.IntegerField, models.DecimalField,
                                  models.FloatField, models.DateField, models.BooleanField)):
                query |= Q(**{f"{field.name}__icontains": filter_value})

        queryset = queryset.filter(query) if query else queryset.none()
    elif filter_value:
        field = fields[filter_field]
        lookup = next((op["lookup"] for op in FILTER_OPERATORS if op["value"] == filter_operator), None)

        if not lookup:
            raise BadRequest(message="Выберите условие фильтра.")

        if filter_operator == "=" and not isinstance(field, (models.CharField, models.TextField)):
            lookup = "exact"

        try:
            queryset = queryset.filter(**{f"{field.name}__{lookup}": filter_value})
        except (FieldError, ValidationError, ValueError, TypeError):
            raise BadRequest(message="Проверьте условие и значение фильтра.")

    if sort_field and sort_direction:
        prefix = "-" if sort_direction == "desc" else ""
        queryset = queryset.order_by(prefix + fields[sort_field].attname)

    return queryset
