import re

from django import forms
from django.core.exceptions import ValidationError

from users.forms.profile import ProfileFields
from users.models.user import User


class UserInitialIntroForm(ProfileFields):
    slug = forms.CharField(
        label="Никнейм",
        required=True,
        max_length=32,
        min_length=3,
        widget=forms.TextInput(attrs={
            "pattern": r"[A-Za-z0-9_\-]+",
            "minlength": 3,
        }),
    )
    full_name = forms.CharField(
        label="Как вас зовут",
        required=True,
        max_length=128
    )
    intro = forms.CharField(
        label="#intro",
        required=True,
        min_length=600,
        max_length=10000,
        widget=forms.Textarea(
            attrs={
                "class": "markdown-editor-full",
                "data-counter": "",
                "data-validate-length": "",
                "placeholder": "Расскажите Клубу о себе...",
            }
        ),
    )
    email_digest_type = forms.ChoiceField(
        label="Подписка на дайджест",
        required=True,
        choices=User.EMAIL_DIGEST_TYPES,
        initial=User.EMAIL_DIGEST_TYPE_DAILY,
        widget=forms.RadioSelect(),
    )
    privacy_policy_accepted = forms.BooleanField(
        label="Даю согласие на обработку своих персональных данных", required=True
    )

    class Meta:
        model = User
        labels = {"email": "E-mail"}
        fields = [
            "slug",
            "full_name",
            "email",
            "avatar",
            "company",
            "position",
            "city",
            "country",
            "bio",
            "referer",
            "email_digest_type",
        ]

    def clean_email(self):
        email = self.cleaned_data["email"].lower()

        if email == self.instance.email:
            return email

        if User.objects.filter(email__iexact=email).exclude(id=self.instance.id).exists():
            raise ValidationError("Пользователь с такой почтой уже существует.")

        return email

    def clean_slug(self):
        slug = self.cleaned_data["slug"]
        slug = str(slug).strip()

        if slug:
            if not re.match(r"^[a-zA-Z0-9-_]+$", slug):
                raise ValidationError("В нике использованы недопустимые знаки")

            is_exists = (
                User.objects.filter(slug__iexact=slug)
                    .exclude(id=self.instance.id if self.instance else None)
                    .exists()
            )

            if not is_exists:
                return slug

        raise ValidationError("Пользователь с таким ником уже существует. Выберите другой")
