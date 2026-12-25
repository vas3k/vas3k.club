import re
from datetime import datetime, timedelta

from django.db.models import Case, Q, Value, When


SEARCH_TYPES = {"post", "comment", "user"}

CUSTOM_FILTER_RE = re.compile(
    r'(?:(?<=^)|(?<=[\s(]))(?P<operator>-author:|author:|-type:|type:|-title:|title:|since:|until:)(?P<value>"[^"]+"|[^\s()]+)',
    re.IGNORECASE,
)


def parse_search_query(query):
    parsed = {
        "query": "",
        "author": None,
        "-author": None,
        "type": None,
        "-type": None,
        "title": None,
        "-title": None,
        "since": None,
        "until": None,
    }
    if not query:
        return parsed

    def _replace_custom_filter(match):
        operator = (match.group("operator") or "").lower()
        value = (match.group("value") or "").strip('"').lower()

        if operator in {"author:", "-author:"} and value:
            parsed["-author" if operator.startswith("-") else "author"] = value
            return " "

        if operator in {"type:", "-type:"} and value in SEARCH_TYPES:
            parsed["-type" if operator.startswith("-") else "type"] = value
            return " "

        if operator in {"title:", "-title:"} and value:
            parsed["-title" if operator.startswith("-") else "title"] = value
            return " "

        if operator == "since:" and value:
            parsed["since"] = value
            return " "

        if operator == "until:" and value:
            parsed["until"] = value
            return " "

        return match.group(0)

    normalized = CUSTOM_FILTER_RE.sub(_replace_custom_filter, query)
    parsed["query"] = normalize_query_operators(normalized)
    return parsed


def normalize_query_operators(query):
    normalized = query.replace("&&", " AND ").replace("&", " AND ").replace("||", " OR ")
    normalized = re.sub(r"\b(and|or)\b", lambda m: m.group(1).upper(), normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"\s+", " ", normalized).strip()

    if not normalized:
        return ""

    # no search terms left (only operators/parentheses)
    terms_only = re.sub(r"\bAND\b|\bOR\b|[()]", " ", normalized, flags=re.IGNORECASE)
    if not terms_only.strip():
        return ""

    return normalized


def parse_date_filter_bounds(value):
    if not value:
        return None

    for fmt, step in (("%Y-%m-%d", "day"), ("%Y-%m", "month"), ("%Y", "year")):
        try:
            start = datetime.strptime(value, fmt)
        except ValueError:
            continue

        if step == "day":
            return start, start + timedelta(days=1)
        if step == "month":
            if start.month == 12:
                return start, start.replace(year=start.year + 1, month=1)
            return start, start.replace(month=start.month + 1)
        return start, start.replace(year=start.year + 1)

    return None


CYRILLIC_TO_LATIN = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}
LATIN_TO_CYRILLIC = {
    **{latin: letter for letter, latin in CYRILLIC_TO_LATIN.items() if latin},
    "iy": "ий", "ey": "ей", "ay": "ай", "ye": "е", "e": "е", "x": "кс", "h": "х", "j": "й", "w": "в", "c": "к",
}
LATIN_NAME_RE = re.compile("|".join(sorted(LATIN_TO_CYRILLIC, key=len, reverse=True)))


EN_KEYS = "`qwertyuiop[]asdfghjkl;'zxcvbnm,."
RU_KEYS = "ёйцукенгшщзхъфывапролджэячсмитьбю"
SWAP_LAYOUT = str.maketrans(EN_KEYS + RU_KEYS, RU_KEYS + EN_KEYS)

NAME_GROUPS = (
    "александр саша саня шура алекс alexander aleksandr alexandr sasha sanya alex",
    "александра саша шура алекс alexandra aleksandra sasha alex",
    "алексей лёша леша алёша алеша алекс alexey aleksey alexei aleksei lesha lyosha alex",
    "анатолий толя anatoly anatoliy tolya",
    "андрей андрюша andrey andrei andryusha",
    "антон антоша anton antosha",
    "артём артем тёма тема artem artyom tyoma",
    "борис боря boris borya",
    "вадим вадик vadim vadik",
    "василий вася vasily vasiliy vasya",
    "виктор витя viktor victor vitya",
    "владимир володя вова vladimir volodya vova",
    "владислав влад vladislav vlad",
    "дмитрий дима митя dmitry dmitriy dmitri dima mitya",
    "евгений женя evgeny evgeniy yevgeny zhenya",
    "евгения женя evgenia evgeniya zhenya",
    "иван ваня ivan vanya",
    "константин костя konstantin kostya",
    "максим макс maxim maksim max maks",
    "михаил миша mikhail mihail misha",
    "николай коля nikolay nikolai kolya",
    "павел паша pavel pasha",
    "пётр петр петя petr pyotr petya",
    "роман рома roman roma",
    "сергей серёжа сережа sergey sergei seryozha serezha",
    "фёдор федор федя fedor fyodor fedya",
    "юрий юра yuri yuriy yury yura",
    "анастасия настя anastasia anastasiya nastya",
    "анна аня anna anya",
    "валерия лера valeria valeriya lera",
    "виктория вика victoria viktoria viktoriya vika",
    "дарья даша daria darya dasha",
    "екатерина катерина катя ekaterina yekaterina katerina katya kate",
    "елена лена elena yelena lena",
    "ирина ира irina ira",
    "ксения ксюша ksenia kseniya xenia ksyusha",
    "мария маша maria mariya masha",
    "наталья наталия наташа natalia natalya natasha",
    "ольга оля olga olya",
    "светлана света svetlana sveta",
    "татьяна таня tatiana tatyana tanya",
    "юлия юля julia yulia yuliya yulya",
)
NAME_ALIASES = {}

for group in NAME_GROUPS:
    names = group.split()

    for spelling in names:
        NAME_ALIASES.setdefault(spelling, set()).update(names)


def user_name_match(query, name="full_name", slug="slug"):
    query = " ".join(query.strip().removeprefix("@").lower().split())

    if not 2 <= len(query) <= 128 or not re.fullmatch(r"[\w`\[\];',. -]+", query):
        return Q(id__in=[]), Value(0.0)

    if query.startswith("-") or any(op in query for op in (" or ", " and ", " -")):
        return Q(id__in=[]), Value(0.0)

    variants = [query]

    if re.search("[а-яё]", query):
        latin = query.translate(str.maketrans(CYRILLIC_TO_LATIN))
        variants.extend([latin, latin.replace("aleks", "alex").replace("iy", "y")])
    elif re.search("[a-z]", query):
        russian = LATIN_NAME_RE.sub(lambda m: LATIN_TO_CYRILLIC[m[0]], query)
        variants.extend([russian, re.sub(r"ы\b", "ий", russian)])

    exact, prefix, word, contains = Q(), Q(), Q(), Q()

    for text in dict.fromkeys(filter(bool, variants)):
        exact |= Q(**{f"{name}__iexact": text}) | Q(**{f"{slug}__iexact": text})
        prefix |= Q(**{f"{name}__istartswith": text}) | Q(**{f"{slug}__istartswith": text})
        word |= Q(**{f"{name}__icontains": f" {text}"})
        contains |= Q(**{f"{name}__icontains": text}) | Q(**{f"{slug}__icontains": text})

    corrected = query.translate(SWAP_LAYOUT)
    layout = Q(**{f"{name}__icontains": corrected}) | Q(**{f"{slug}__icontains": corrected})
    layout_prefix = Q(**{f"{name}__istartswith": corrected}) | Q(**{f"{slug}__istartswith": corrected})
    aliases = NAME_ALIASES.get(query, set()) | NAME_ALIASES.get(corrected, set())
    alias_match = Q(id__in=[])

    if aliases:
        # Only dictionary entries go into the regex. Match whole names, never parts of surnames.
        pattern = "^(" + "|".join(sorted(aliases)) + ")"
        alias_match = Q(**{f"{name}__iregex": pattern + "( |$)"}) | Q(**{f"{slug}__iregex": pattern + "$"})

    rank = Case(
        When(**{f"{slug}__iexact": query}, then=6.0),
        When(exact, then=4.0),
        When(prefix, then=1.0),
        When(word, then=0.8),
        When(layout_prefix, then=0.7),
        When(alias_match, then=0.6),
        When(contains, then=0.1),
        When(layout, then=0.05),
        default=0.0,
    )
    return contains | layout | alias_match, rank
