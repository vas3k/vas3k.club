import re
from html import unescape
from urllib.parse import parse_qs, urlencode, urlsplit

CUSTOM_ICONS = {
    "m.youtube.com": """<i class="fab fa-youtube"></i>""",
    "youtube.com": """<i class="fab fa-youtube"></i>""",
    "youtu.be": """<i class="fab fa-youtube"></i>""",
    "music.youtube.com": """<i class="fab fa-youtube"></i>""",
    "youtube-nocookie.com": """<i class="fab fa-youtube"></i>""",
    "x.com": """<i class="fab fa-twitter"></i>""",
    "github.com": """<i class="fab fa-github"></i>""",
    "twitter.com": """<i class="fab fa-twitter"></i>""",
    "facebook.com": """<i class="fab fa-facebook"></i>""",
    "patreon.com": """<i class="fab fa-patreon"></i>""",
    "apple.com": """<i class="fab fa-apple"></i>""",
    "vk.com": """<i class="fab fa-vk"></i>""",
    "medium.com": """<i class="fab fa-medium"></i>""",
    "reddit.com": """<i class="fab fa-reddit"></i>""",
    "redd.it": """<i class="fab fa-reddit"></i>""",
    "t.me": """<i class="fab fa-telegram-plane"></i>""",
    "telegram.me": """<i class="fab fa-telegram-plane"></i>""",
    "spotify.com": """<i class="fab fa-spotify"></i>""",
    "soundcloud.com": """<i class="fab fa-soundcloud"></i>""",
    "twitch.tv": """<i class="fab fa-twitch"></i>""",
    "instagram.com": """<i class="fab fa-instagram"></i>""",
    "linkedin.com": """<i class="fab fa-linkedin"></i>""",
    "gitlab.com": """<i class="fab fa-gitlab"></i>""",
    "stackoverflow.com": """<i class="fab fa-stack-overflow"></i>""",
    "stackexchange.com": """<i class="fab fa-stack-overflow"></i>""",
    "wikipedia.org": """<i class="fab fa-wikipedia-w"></i>""",
    "amazon.com": """<i class="fab fa-amazon"></i>""",
    "amazon.de": """<i class="fab fa-amazon"></i>""",
    "steampowered.com": """<i class="fab fa-steam"></i>""",
    "steamcommunity.com": """<i class="fab fa-steam"></i>""",
    "discord.com": """<i class="fab fa-discord"></i>""",
    "discord.gg": """<i class="fab fa-discord"></i>""",
    "figma.com": """<i class="fab fa-figma"></i>""",
    "google.com": """<i class="fab fa-google"></i>""",
    "news.ycombinator.com": """<i class="fab fa-hacker-news"></i>""",
    "dev.to": """<i class="fab fa-dev"></i>""",
    "substack.com": """<i class="fas fa-newspaper"></i>""",
    "habr.com": """<i class="fas fa-newspaper"></i>""",
    "arxiv.org": """<i class="fas fa-book"></i>""",
}


def parse_youtube_url(value):
    url = parse_embed_url(value)

    if not url:
        return None

    domain = url.hostname.removeprefix("www.")

    if domain not in ("youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be", "youtube-nocookie.com"):
        return None

    query = parse_qs(url.query)
    path = url.path.strip("/").split("/")
    video = ""

    if domain == "youtu.be" and len(path) == 1:
        video = path[0]
    elif path == ["watch"]:
        video = query.get("v", [""])[0]
    elif len(path) == 2 and path[0] in ("shorts", "live", "embed"):
        video = path[1]

    video = video if re.fullmatch(r"[A-Za-z0-9_-]{11}", video) else ""
    playlist = query.get("list", [""])[0]
    params = {}

    if re.fullmatch(r"[A-Za-z0-9_-]{1,128}", playlist) and (
        video or path in (["playlist"], ["watch"], ["embed"], ["embed", "videoseries"])
    ):
        params.update(list=playlist, listType="playlist")

    if not video and "list" not in params:
        return None

    timestamp = query.get("start", query.get("t", [""]))[0]
    time_match = re.fullmatch(r"(?:([0-9]{1,7})h)?(?:([0-9]{1,7})m)?(?:([0-9]{1,7})s)?", timestamp)

    if re.fullmatch(r"[0-9]{1,7}", timestamp):
        params["start"] = int(timestamp)
    elif time_match and timestamp:
        params["start"] = sum(int(value or 0) * unit for value, unit in zip(time_match.groups(), (3600, 60, 1)))

    embed_url = f"https://www.youtube.com/embed/{video}"

    if params:
        embed_url += "?" + urlencode(params)

    return {
        "video_id": video, "embed_url": embed_url, "title": "YouTube",
        "layout": "vertical" if path[0] == "shorts" else "video",
    }


def parse_embed_url(value):
    try:
        url = urlsplit(value or "")

        if url.scheme in ("http", "https") and url.hostname and not url.username and not url.password:
            return url
    except ValueError:
        pass

    return None


def parse_file_url(value, extensions):
    url = parse_embed_url(value)

    if url and url.path.lower().endswith(extensions):
        return {"url": value}

    return None


def parse_image_url(value):
    return parse_file_url(value, (".jpg", ".jpeg", ".gif", ".png", ".webp", ".svg"))


def parse_video_url(value):
    return parse_file_url(value, (".mov", ".mp4"))


def parse_favicon_url(value):
    return parse_file_url(value, (".jpg", ".jpeg", ".gif", ".png", ".webp", ".svg", ".ico"))


def parse_tweet_url(value):
    url = parse_embed_url(value)

    if not url or url.hostname.removeprefix("www.") not in ("twitter.com", "mobile.twitter.com", "x.com"):
        return None

    parts = url.path.strip("/").split("/")

    if len(parts) != 3 or parts[1] != "status" or not parts[2].isascii() or not parts[2].isdigit():
        return None

    return {"url": f"https://twitter.com/{parts[0]}/status/{parts[2]}"}


def find_image_urls(text):
    urls = (unescape(match) for match in re.findall(r"https?://[^\s<>\"']+", text))
    return [url for url in urls if parse_image_url(url)]


def parse_social_url(value):
    url = parse_embed_url(value)

    if not url:
        return None

    host = url.hostname.removeprefix("www.")
    path = url.path.strip("/").split("/")

    if host == "tiktok.com" and len(path) == 3 and path[0].startswith("@") and path[1] == "video":
        if re.fullmatch(r"[0-9]{1,25}", path[2]):
            return {
                "embed_url": f"https://www.tiktok.com/player/v1/{path[2]}?autoplay=0",
                "title": "TikTok", "layout": "vertical",
            }

    if host == "soundcloud.com" and re.fullmatch(r"/[A-Za-z0-9_-]+/(?:sets/)?[A-Za-z0-9_-]+/?", url.path):
        params = urlencode({"url": f"https://soundcloud.com{url.path}", "auto_play": "false"})
        return {
            "embed_url": f"https://w.soundcloud.com/player/?{params}",
            "title": "SoundCloud", "layout": "audio",
        }

    if host == "open.spotify.com":
        if path[0].startswith("intl-"):
            path = path[1:]

        if len(path) == 2 and path[0] in ("track", "album", "playlist", "artist", "episode", "show"):
            if re.fullmatch(r"[A-Za-z0-9]{22}", path[1]):
                return {
                    "embed_url": f"https://open.spotify.com/embed/{path[0]}/{path[1]}",
                    "title": "Spotify", "layout": "audio",
                }

    return None
