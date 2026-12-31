from django import forms
from django.core import signing
from django.forms import ModelForm

from common.data.countries import COUNTRIES
from common.forms import ImageUploadField
from users.models.user import User


class ProfileFields(ModelForm):
    avatar = ImageUploadField(
        label="Аватар",
        required=False,
        resize=(512, 512),
        convert_to="jpg",
    )
    city = forms.CharField(
        label="Город",
        required=True,
        max_length=120,
        widget=forms.TextInput(attrs={"data-initial-prop": "initialCity"}),
    )
    country = forms.ChoiceField(
        label="Страна",
        choices=[("", "Выберите страну"), *COUNTRIES],
        widget=forms.Select(attrs={"data-initial-prop": "initialCountry"}),
        required=True
    )
    latitude = forms.FloatField(label="Широта", required=False, min_value=-90, max_value=90)
    longitude = forms.FloatField(label="Долгота", required=False, min_value=-180, max_value=180)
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
    referer = forms.CharField(
        label="Кто рассказал вам про Клуб?",
        required=False,
        max_length=128,
    )

    def pending_avatar(self):
        if self.is_bound and self.errors and "avatar" not in self.errors:
            avatar = self.cleaned_data.get("avatar")

            if avatar and avatar != self.initial.get("avatar"):
                return signing.dumps(avatar, salt=f"profile-avatar:{self.instance.id}")

    def clean_avatar(self):
        avatar = self.cleaned_data["avatar"]

        if "avatar" in self.files:
            if not avatar:
                raise forms.ValidationError("Не удалось загрузить аватар. Попробуйте ещё раз.")

            return avatar

        pending = self.data.get("pending_avatar")

        if pending:
            try:
                return signing.loads(pending, salt=f"profile-avatar:{self.instance.id}", max_age=24 * 60 * 60)
            except signing.BadSignature:
                raise forms.ValidationError("Загрузите аватар ещё раз.")

        return avatar

    def clean(self):
        cleaned_data = super().clean()
        latitude = cleaned_data.get("latitude")
        longitude = cleaned_data.get("longitude")

        geo = self.instance.geo or {}

        if latitude is None or longitude is None:
            if "country" in self.changed_data or "city" in self.changed_data:
                self.instance.geo = None
            return cleaned_data

        if (latitude, longitude) != (geo.get("latitude", 0), geo.get("longitude", 0)):
            self.instance.geo = {"latitude": latitude, "longitude": longitude, "precise": True}

        return cleaned_data


class ProfileEditForm(ProfileFields):
    profile_publicity_level = forms.ChoiceField(
        label="Уровень публичности профиля",
        choices=User.PUBLICITY_LEVELS,
        initial=User.PUBLICITY_LEVEL_NORMAL,
        widget=forms.RadioSelect(),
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
