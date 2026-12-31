from collections import Counter
from datetime import datetime

from zoneinfo import ZoneInfo
from django import forms
from django.conf import settings
from django.contrib.postgres.forms import SimpleArrayField
from django.core.exceptions import ValidationError
from django.core.validators import MinLengthValidator
from django.utils.dates import MONTHS
from slugify import slugify_filename

from common.embeds import parse_embed_url
from common.regexp import EMOJI_RE
from posts.models.post import Post
from common.forms import ImageUploadField
from rooms.models import Room
from tags.models import Tag
from users.models.user import User


class CollectibleTagField(forms.CharField):
    widget = forms.TextInput(attrs={
        "minlength": 5,
        "maxlength": 32,
        "title": "Тег обязан начинаться с emoji, потом пробел, а потом название не длиннее 32 символов"
    })

    def bound_data(self, data, initial):
        return initial if data is None else data

    def prepare_value(self, value):
        if value and " " not in value:
            tag = Tag.objects.filter(code=value).first()
            if tag:
                return tag.name
        return value

    def clean(self, value):
        value = super().clean(value)
        if not value:
            return None

        if " " not in value:
            raise ValidationError("Тег обязан начинаться с emoji, потом идёт пробел, потом название")

        tag_emoji, tag_text = value.split(" ", 1)
        if not EMOJI_RE.match(tag_emoji):
            raise ValidationError("Тег обязан начинаться с emoji")

        if not tag_text:
            raise ValidationError("Название тега не может быть пустым")

        tag_code = slugify_filename(value).lower()
        if not tag_code:
            raise ValidationError("Добавьте в название тега буквы или цифры")
        if len(tag_code) > self.max_length:
            raise ValidationError("Сократите название тега — после транслитерации оно длиннее 32 символов")
        return tag_code


class AbstractPostForm(forms.ModelForm):
    room = forms.ModelChoiceField(
        label="Комната",
        required=False,
        blank=True,
        queryset=Room.visible_rooms().order_by("title"),
    )
    collectible_tag_code = CollectibleTagField(
        label="Прикрепить коллекционный тег",
        max_length=32,
        required=False,
    )
    is_room_only = forms.BooleanField(
        label="Пост только для этой комнаты (не отображается на главной)",
        initial=False,
        required=False
    )
    is_public = forms.ChoiceField(
        label="Виден ли в большой интернет?",
        choices=((True, "Публичный пост"), (False, "Только для своих")),
        widget=forms.RadioSelect,
    )

    class Meta:
        abstract = True

    # Unmounted pickers omit their fields. An explicit empty value clears the selection.
    def clean_room(self):
        if "room" not in self.data:
            return self.instance.room

        return self.cleaned_data["room"]

    def clean_collectible_tag_code(self):
        if "collectible_tag_code" not in self.data:
            return self.instance.collectible_tag_code

        return self.cleaned_data["collectible_tag_code"]

    def clean_is_room_only(self):
        if "room" not in self.data and self.instance.room_id:
            return self.instance.is_room_only

        room_only = self.cleaned_data["is_room_only"]

        # Moderation can hide a post from the main feed without assigning a room.
        if self.instance.is_room_only and not self.instance.room_id and not self.cleaned_data.get("room"):
            return True

        if room_only and not self.cleaned_data.get("room"):
            raise ValidationError("Выбери комнату для публикации")

        if self.instance.is_room_only and not room_only and self.instance.moderation_status in (
            Post.MODERATION_APPROVED, Post.MODERATION_FORGIVEN
        ):
            raise ValidationError("Нельзя вытаскивать посты обратно из комнат. Только модератор может это сделать")

        return room_only


class IntroForm(forms.ModelForm):
    text = forms.CharField(
        label="Текст интро",
        required=True,
        max_length=500000,
        min_length=600,
        widget=forms.Textarea(
            attrs={
                "data-counter": "",
                "data-validate-length": "",
                "class": "markdown-editor-full",
            }
        ),
    )

    class Meta:
        model = Post
        fields = [
            "text",
        ]


class CoauthoredPostForm(AbstractPostForm):
    coauthors = SimpleArrayField(
        forms.CharField(max_length=32),
        max_length=10,
        label="Соавторы поста",
        required=False,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if self.instance.author_id:
            self.initial["coauthors"] = [
                slug for slug in self.initial.get("coauthors", []) if slug != self.instance.author.slug
            ]

        # A picker that failed to mount sends no field. Keep the selection on validation retries too.
        if self.is_bound and "coauthors" not in self.data and self.initial.get("coauthors"):
            self.data = self.data.copy()
            self.data["coauthors"] = ",".join(self.initial["coauthors"])

    def clean_coauthors(self):
        coauthors = self.cleaned_data.get("coauthors")
        if not coauthors:
            return []
        coauthors = [coauthor.removeprefix("@") for coauthor in coauthors]

        if self.instance.author_id:
            coauthors = [coauthor for coauthor in coauthors if coauthor != self.instance.author.slug]

        duplicated_coauthors = [slug for slug, count in Counter(coauthors).items() if count > 1]
        if duplicated_coauthors:
            raise ValidationError("Пользователи уже соавторы: {}".format(', '.join(duplicated_coauthors)))

        existing = set(User.objects.filter(slug__in=coauthors).values_list("slug", flat=True))
        non_existing_coauthors = [slug for slug in coauthors if slug not in existing]

        if non_existing_coauthors:
            raise ValidationError("Несуществующие пользователи: {}".format(', '.join(non_existing_coauthors)))

        return coauthors


class PostTextForm(CoauthoredPostForm):
    title = forms.CharField(
        label="Заголовок",
        required=True,
        max_length=128,
    )
    text = forms.CharField(
        label="Текст поста",
        required=True,
        max_length=500000,
        widget=forms.Textarea(
            attrs={
                "maxlength": 500000,
                "class": "markdown-editor-full",
                "placeholder": "Дорогой Мартин Алексеевич…"
            }
        ),
    )

    class Meta:
        model = Post
        fields = [
            "title",
            "text",
            "room",
            "coauthors",
            "collectible_tag_code",
            "is_room_only",
            "is_public",
        ]


class PostLinkForm(AbstractPostForm):
    preview = None
    preview_title = forms.CharField(required=False, widget=forms.HiddenInput)
    preview_description = forms.CharField(required=False, widget=forms.HiddenInput)
    preview_image = forms.CharField(required=False, widget=forms.HiddenInput)

    url = forms.URLField(
        label="Ссылка",
        required=True,
        max_length=Post._meta.get_field("url").max_length,
        widget=forms.TextInput(attrs={"placeholder": "https://…", "inputmode": "url"}),
    )
    title = forms.CharField(
        label="Заголовок",
        required=True,
        max_length=128,
    )
    text = forms.CharField(
        label="TL;DR",
        required=True,
        max_length=50000,
        widget=forms.Textarea(
            attrs={
                "minlength": 350,
                "maxlength": 50000,
                "class": "markdown-editor-full",
                "placeholder": "Напишите TL;DR чтобы сэкономить другим время."
                               "\n\nКоротко расскажите о чем ссылка, перечислите основные моменты, "
                               "которые вас зацепили, и почему каждый из нас должен пойти её прочитать."
                               "\n\nЕсли тема подразумевает дискуссию — задайте пару вопросов от себя.",
            }
        ),
    )

    class Meta:
        model = Post
        fields = [
            "title",
            "text",
            "url",
            "room",
            "collectible_tag_code",
            "is_room_only",
            "is_public",
        ]

    def clean(self):
        data = super().clean()

        if "url" not in self.changed_data:
            return data

        preview = {}
        image = data.get("preview_image", "")

        if data.get("preview_title"):
            preview["title"] = data["preview_title"][:512]
        if data.get("preview_description"):
            preview["description"] = data["preview_description"][:2048]
        if len(image) <= 2048 and parse_embed_url(image):
            preview["image"] = image

        if self.errors:
            self.preview = preview or None
            return data

        # Replacing the URL invalidates the old preview, but not other post metadata.
        metadata = dict(self.instance.metadata or {})

        for key in ("url", "domain", "title", "favicon", "summary", "image", "description"):
            metadata.pop(key, None)

        self.instance.image = None
        self.instance.metadata = {**metadata, **preview}
        return data


class PostQuestionForm(AbstractPostForm):
    title = forms.CharField(
        label="Заголовок",
        required=True,
        max_length=128,
    )
    text = forms.CharField(
        label="Развернутая версия",
        required=True,
        max_length=500000,
        widget=forms.Textarea(
            attrs={
                "maxlength": 500000,
                "class": "markdown-editor-full",
                "placeholder": "Больше подробностей — быстрее кто-нибудь сможет вам помочь. "
                               "Но и перебарщивать не стоит. "
                               "\n\nОсобенно полезно будет узнать какие решения "
                               "вы уже попробовали и почему они не подошли.",
            }
        ),
    )

    class Meta:
        model = Post
        fields = [
            "title",
            "text",
            "room",
            "collectible_tag_code",
            "is_room_only",
            "is_public"
        ]


class PostRequestForm(forms.ModelForm):
    def save(self, commit=True):
        self.instance.is_public = False
        return super().save(commit=commit)

    title = forms.CharField(
        label="Хочу пост:",
        required=True,
        max_length=128,
    )
    text = forms.CharField(
        label=(
            "Расскажите подробнее о чем бы вы хотели прочитать в посте, "
            "на какие вопросы получить ответы и какой личный опыт интересует 👇"
        ),
        required=True,
        max_length=5000,
        widget=forms.Textarea(
            attrs={
                "maxlength": 5000,
                "class": "markdown-editor-full",
                "placeholder": (
                    "Чтобы автору не пришлось переспрашивать вас в комментах "
                    "«а про что конкретно хотелось бы узнать?», опишите все свои вопросы здесь..."
                )
            }
        ),
    )

    class Meta:
        model = Post
        fields = [
            "title",
            "text",
        ]


class PostEventForm(CoauthoredPostForm):
    def __init__(self, *args, **kwargs):
        instance = kwargs.get("instance")
        if instance and instance.metadata:
            kwargs.update(initial={
                "event_day": instance.metadata.get("event", {}).get("day") or datetime.utcnow().day,
                "event_month": instance.metadata.get("event", {}).get("month") or datetime.utcnow().month,
                "event_time": instance.metadata.get("event", {}).get("time") or "00:00",
                "event_timezone": instance.metadata.get("event", {}).get("timezone") or "UTC",
                "event_location": instance.metadata.get("event", {}).get("location") or "",
            })
        super().__init__(*args, **kwargs)

        times = {f"{hour:02}:{minute:02}" for hour in range(24) for minute in range(0, 60, 15)}
        # Preserve off-grid times from the old free-form input.
        current = self.initial.get("event_time")

        if current:
            if len(current) == 8:
                current = self.initial["event_time"] = current.removesuffix(":00")

            times.add(current)

        self.fields["event_time"].widget.choices = [(time, time) for time in sorted(times)]

    title = forms.CharField(
        label="Название события",
        required=True,
        max_length=128,
    )
    event_day = forms.ChoiceField(
        label="День",
        required=True,
        initial=lambda: datetime.utcnow().day,
        choices=[(i, i) for i in range(1, 32)],
    )
    event_month = forms.ChoiceField(
        label="Месяц",
        required=True,
        initial=lambda: datetime.utcnow().month,
        choices=MONTHS.items(),
    )
    event_time = forms.TimeField(
        label="Время",
        required=True,
        initial="10:00",
        widget=forms.Select,
    )
    event_timezone = forms.ChoiceField(
        label="Часовой пояс",
        required=True,
        choices=settings.SUPPORTED_TIME_ZONES
    )
    event_location = forms.CharField(
        label="Локейшен",
        required=True,
        max_length=140,
        widget=forms.TextInput(attrs={"placeholder": "Адрес или ссылка на созвон"}),
    )
    text = forms.CharField(
        label="Развернутое описание",
        required=True,
        max_length=500000,
        initial="Расскажите кратко, что за мероприятие и зачем туда идти: "
                "какой формат, какие активности планируются. "
                "Если это серия ивентов, дайте ссылку на предыдущее или расскажите, как прошло.\n\n"
                "# Для кого мероприятие\n\n"
                "Если мероприятие тематическое (например, киноклуб или хакатон), "
                "расскажите какой минимальный порог вхождения или как нужно подготовиться.\n"
                "Зовёте в бар? Расскажите, чем он знаменит и что в меню.\n\n"
                "# Регистрация\n\n"
                "Если требуется регистрация, то как это сделать, например, "
                "заполнить форму или отметиться в комментариях.\n\n"
                "# Где и когда\n\n"
                "Во сколько запланирован сбор и до скольких примерно продлится мероприятие. "
                "Как найти вход, приложите ссылку на карту или нарисуйте маршрут.\n\n"
                "# Ограничения\n\n"
                "Есть ограничения по вместимости? Не пускают с собаками? Нельзя алкоголь?\n"
                "# Контакты\n\n"
                "Контакты организаторов или чатик, "
                "куда можно присылать вопросы и обсуждать организацию.",
        widget=forms.Textarea(
            attrs={
                "maxlength": 500000,
                "class": "markdown-editor-full",
            }
        ),
    )

    class Meta:
        model = Post
        fields = [
            "title",
            "text",
            "room",
            "coauthors",
            "collectible_tag_code",
            "is_room_only",
            "is_public"
        ]

    def clean(self):
        cleaned_data = super().clean()

        if "event_month" not in cleaned_data or "event_day" not in cleaned_data:
            return cleaned_data

        published = self.instance.published_at or datetime.utcnow()
        month = int(cleaned_data["event_month"])
        year = published.year + 1 if month < published.month else published.year

        try:
            datetime(year, month, int(cleaned_data["event_day"]))
        except ValueError:
            raise ValidationError({"event_day": "Несуществующая дата"})

        if self.errors:
            return cleaned_data

        metadata = self.instance.metadata or {}
        self.instance.metadata = {
            **metadata,
            "event": {
                "participants": [],
                **metadata.get("event", {}),
                "day": cleaned_data["event_day"],
                "month": cleaned_data["event_month"],
                "time": str(cleaned_data["event_time"]),
                "timezone": cleaned_data["event_timezone"],
                "utc_offset": datetime.now(ZoneInfo(cleaned_data["event_timezone"])).utcoffset().total_seconds() // 60,
                "location": cleaned_data["event_location"],
            },
        }
        return cleaned_data


class PostProjectForm(CoauthoredPostForm):
    MIN_TEXT_LENGTH = 1500

    title = forms.CharField(
        label="Название проекта",
        required=True,
        max_length=128,
    )
    url = forms.URLField(
        label="Ссылка на страницу проекта 👇",
        required=True,
        max_length=Post._meta.get_field("url").max_length,
        widget=forms.TextInput(attrs={"placeholder": "https://"}),
    )
    image = ImageUploadField(
        label="Скриншот или иконка",
        required=True,
        resize=(1024, 1024),
    )
    text = forms.CharField(
        label="Описание",
        required=True,
        initial="### Что за проект и для кого он?\n\n\n\n"
                "### Как появилась идея? Что вдохновило?\n\n\n\n"
                "### Что вошло в прототип и сколько времени на него было потрачено?\n\n\n\n"
                "### Какой технологический стек вы использовали? Почему?\n\n\n\n"
                "### Как вы запускались и искали первых пользователей?\n\n\n\n"
                "### С какими самыми неожиданными трудностями пришлось столкнуться?\n\n\n\n"
                "### Сколько потратили и заработали? Есть идеи как это можно монетизировать?\n\n\n\n"
                "### Какие планы на будущее?\n\n\n\n"
                "### Нужны ли какие-то советы или помощь Клуба?\n\n\n\n"
                "### Какой совет вы бы сами могли дать идущим по вашим стопам?\n\n",
        max_length=500000,
        widget=forms.Textarea(
            attrs={
                "maxlength": 500000,
                "class": "markdown-editor-full",
                "data-counter": MIN_TEXT_LENGTH,
                "data-counter-label": "Для публикации ",
                "placeholder": "Расскажите подробности о вашем проекте!"
                               "\n- В чем его суть и как он помогает людям?"
                               "\n- Как появилась идея?"
                               "\n- Какой технический стек вы использовали?"
                               "\n- С какими самыми неожиданными трудностями вы столкнулись?"
                               "\n- Сколько в итоге потратили и заработали?"
                               "\n- Нужны ли какие-то советы или помощь Клуба?"
            }
        ),
    )

    def clean_image(self):
        image = self.cleaned_data["image"]
        if not image:
            if "image" in self.files:
                raise ValidationError("Не удалось загрузить изображение. Проверьте файл и попробуйте ещё раз.")
            raise ValidationError("Добавьте скриншот или иконку проекта.")
        return image

    def clean_text(self):
        text = self.cleaned_data["text"]

        if self.data.get("action") == "publish" or not self.instance.is_draft:
            MinLengthValidator(self.MIN_TEXT_LENGTH)(text)

        return text

    class Meta:
        model = Post
        fields = [
            "title",
            "text",
            "room",
            "url",
            "image",
            "coauthors",
            "collectible_tag_code",
            "is_room_only",
            "is_public",
        ]


class PostBattleForm(AbstractPostForm):
    def __init__(self, *args, **kwargs):
        instance = kwargs.get("instance")
        if instance and instance.metadata:
            kwargs.update(initial={
                "side_a": instance.metadata.get("battle", {}).get("sides", {}).get("a", {}).get("name") or "",
                "side_b": instance.metadata.get("battle", {}).get("sides", {}).get("b", {}).get("name") or "",
            })
        super().__init__(*args, **kwargs)

    side_a = forms.CharField(
        label="Первая сторона",
        widget=forms.Textarea(attrs={"rows": 3, "aria-label": "Первая сторона"}),
        required=True,
        max_length=64,
    )
    side_b = forms.CharField(
        label="Вторая сторона",
        widget=forms.Textarea(attrs={"rows": 3, "aria-label": "Вторая сторона"}),
        required=True,
        max_length=64,
    )
    text = forms.CharField(
        label="Суть",
        required=True,
        max_length=500000,
        widget=forms.Textarea(
            attrs={
                "maxlength": 5000,
                "class": "markdown-editor-full",
                "placeholder": "Не все логические дилеммы очевидны с первого взгляда. "
                               "Дайте нам немного контекста.\n\n"
                               "Старайтесь не давать субъективных оценок. "
                               "Ваше мнение может повлиять на участников и исказить результаты. "
                               "Лучше напишите его первым комментарием после публикации батла.",
            }
        ),
    )

    class Meta:
        model = Post
        fields = [
            "text",
            "room",
            "collectible_tag_code",
            "is_room_only",
            "is_public",
        ]

    def clean(self):
        cleaned_data = super().clean()
        if self.errors:
            return cleaned_data

        for side in ("side_a", "side_b"):
            cleaned_data[side] = " ".join(cleaned_data[side].splitlines())

        self.instance.metadata = {
            **(self.instance.metadata or {}),
            "battle": {
                "sides": {
                    "a": {"name": cleaned_data["side_a"]},
                    "b": {"name": cleaned_data["side_b"]},
                }
            }
        }
        self.instance.title = f"{cleaned_data['side_a']} или {cleaned_data['side_b']}"
        cleaned_data["title"] = self.instance.title
        return cleaned_data


class PostGuideForm(CoauthoredPostForm):
    title = forms.CharField(
        label="Заголовок",
        required=True,
        max_length=128,
    )
    text = forms.CharField(
        label="Текст путеводителя",
        required=True,
        max_length=500000,
        initial="Напишите пару предложений введения: чем славится ваш город, как он появился и зачем в него ехать?\n\n"
                "# Карта города\n\n"
                "Обведите на ней все главные места — где центр, где тусить, где жить, где есть, где ходить. "
                "Можете использовать скриншоты с сервиса hoodmaps.com, можете нарисовать свою карту, как удобнее. "
                "Можно даже несколько.\n\n"
                "# Основная информация\n\n"
                "- **Валюта**\n"
                "   - [название, курс и как проще его запомнить]\n"
                "- **Население**\n"
                "   - [количество человек]\n"
                "- **Визы**\n"
                "   - [нужна ли соклубникам виза, паспорт и какой]\n"
                "- **Когда лучше всего приезжать?**\n"
                "   - [месяц или сезон]\n"
                "- **Что обязательно взять с собой?**\n"
                "   - [переходник для розеток, крем от солнца, или просто ничего]\n"
                "- **Как лучше добраться из аэропорта?**\n"
                "   - [можно несколько вариантов, укажите примерные цены]\n"
                "- **Как лучше перемещаться по городу?**\n"
                "   - [взять билет на транспорт или пользоваться такси?]\n"
                "- **Как вызывать такси?**\n"
                "   - [название приложения или телефон]\n"
                "- **Есть ли доставка еды?**\n"
                "   - [название приложения]\n"
                "- **Какую купить туристическую симку?**\n"
                "   - [название и как купить]\n"
                "- **Можно ли везде платить картой?**\n"
                "   - [да, либо сумма денег, которую надо снять]\n"
                "- **Можно ли пить воду из крана?**\n"
                "   - [да/нет/ваш вариант]\n"
                "- **Главные супермаркеты для еды?**\n"
                "   - [названия и чем отличаются]\n"
                "- **Говорят ли люди на улице по-английски?**\n"
                "   - [и как к ним обращаться за помощью]\n"
                "- **Что нужно 100% увидеть и попробовать?**\n"
                "   - [места, люди, явления]\n"
                "- **Чего остерегаться?**\n"
                "   - [места, люди, явления]\n"
                "- **Сколько в среднем стоит 1 шаурма?**\n"
                "   - [в местной валюте]\n\n"
                "# Основной маршрут туриста\n\n"
                "...\n\n"
                "# «Нетуристические» маршруты\n\n"
                "...\n\n"
                "# Где жить?\n\n"
                "...\n\n"
                "# Где и что поесть/выпить?\n\n"
                "...\n\n"
                "# Где затусить вечером?\n\n"
                "...\n\n"
                "# Опционально: где еще стоит побывать? Советы от местных\n\n"
                "...\n\n"
                "# Опционально: что можно купить чтобы увезти с собой\n\n"
                "...\n\n"
                "# Опционально: разговорник и основные фразы\n\n"
                "...\n\n",
        widget=forms.Textarea(
            attrs={
                "maxlength": 500000,
                "class": "markdown-editor-full",
            }
        ),
    )

    class Meta:
        model = Post
        fields = [
            "title",
            "text",
            "room",
            "coauthors",
            "collectible_tag_code",
            "is_room_only",
            "is_public",
        ]


class PostThreadForm(CoauthoredPostForm):
    title = forms.CharField(
        label="Заголовок",
        required=True,
        max_length=128,
    )
    text = forms.CharField(
        label="Текст треда",
        required=True,
        max_length=500000,
        widget=forms.Textarea(
            attrs={
                "maxlength": 500000,
                "class": "markdown-editor-full",
                "placeholder": "Что собираем в треде? Опишите тему и правила для участников."
            }
        ),
    )
    comment_template = forms.CharField(
        label="Шаблон комментария",
        required=True,
        max_length=5000,
        widget=forms.Textarea(
            attrs={
                "maxlength": 5000,
                "class": "markdown-editor-full",
                "placeholder": "**Что рекомендуете?**\n\n**Чем понравилось?**\n\n**Где найти?**"
            }
        ),
    )

    class Meta:
        model = Post
        fields = [
            "title",
            "text",
            "comment_template",
            "room",
            "coauthors",
            "collectible_tag_code",
            "is_room_only",
            "is_public",
        ]


POST_TYPE_MAP = {
    Post.TYPE_INTRO: IntroForm,
    Post.TYPE_POST: PostTextForm,
    Post.TYPE_DOCS: PostTextForm,
    Post.TYPE_LINK: PostLinkForm,
    Post.TYPE_QUESTION: PostQuestionForm,
    Post.TYPE_PROJECT: PostProjectForm,
    Post.TYPE_BATTLE: PostBattleForm,
    Post.TYPE_EVENT: PostEventForm,
    Post.TYPE_GUIDE: PostGuideForm,
    Post.TYPE_THREAD: PostThreadForm,
    Post.TYPE_REQUEST: PostRequestForm,
}
