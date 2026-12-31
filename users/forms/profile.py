from django import forms
from django.forms import ModelForm

from common.data.countries import COUNTRIES
from common.forms import ImageUploadField
from users.models.user import User


class ProfileEditForm(ModelForm):
    avatar = ImageUploadField(
        label="Аватар",
        required=False,
        resize=(512, 512),
        convert_to="jpg",
    )
    city = forms.CharField(
        label="город",
        required=True,
        max_length=120
    )
    country = forms.ChoiceField(
        label="Страна",
        choices=COUNTRIES,
        required=True
    )
    latitude = forms.FloatField(label="Широта", min_value=-90, max_value=90)
    longitude = forms.FloatField(label="Долгота", min_value=-180, max_value=180)
    bio = forms.CharField(
        label="Ссылочки на себя и всякое такое",
        required=True,
        max_length=1024,
        widget=forms.Textarea(attrs={"maxlength": 1024}),
    )
    company = forms.CharField(
        label="Компания",
        required=True,
        max_length=128
    )
    position = forms.CharField(
        label="Должность или что вы делаете",
        required=True,
        max_length=128
    )
    profile_publicity_level = forms.ChoiceField(
        label="Уровень публичности профиля",
        choices=User.PUBLICITY_LEVELS,
        initial=User.PUBLICITY_LEVEL_NORMAL,
        widget=forms.RadioSelect(),
    )
    referer = forms.CharField(
        label="Кто рассказал вам про Клуб?",
        required=False,
        max_length=128,
    )

    class Meta:
        model = User
        fields = [
            "avatar",
            "company",
            "position",
            "city",
            "country",
            "bio",
            "profile_publicity_level",
            "referer",
        ]

    def clean(self):
        cleaned_data = super().clean()
        latitude = cleaned_data.get("latitude")
        longitude = cleaned_data.get("longitude")

        geo = self.instance.geo or {}

        if latitude is None or longitude is None:
            return cleaned_data

        if (latitude, longitude) != (geo.get("latitude", 0), geo.get("longitude", 0)):
            self.instance.geo = {"latitude": latitude, "longitude": longitude, "precise": True}

        return cleaned_data


class NotificationsEditForm(ModelForm):
    email_digest_type = forms.ChoiceField(
        label="Тип email-дайджеста",
        required=True,
        choices=User.EMAIL_DIGEST_TYPES,
        initial=User.EMAIL_DIGEST_TYPE_WEEKLY,
        widget=forms.RadioSelect(),
    )

    class Meta:
        model = User
        fields = [
            "email_digest_type",
        ]
