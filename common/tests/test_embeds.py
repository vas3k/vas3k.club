from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup
from django.test import SimpleTestCase

from common.embeds import (
    find_image_urls, parse_favicon_url, parse_image_url, parse_social_url,
    parse_tweet_url, parse_video_url, parse_youtube_url,
)

from common.markdown.markdown import markdown_email, markdown_text, markdown_tg
from posts.templatetags.posts import link_summary


class TestEmbedParsers(SimpleTestCase):
    def test_media_extensions_are_checked_in_path_not_query(self):
        for parser, extension in [(parse_image_url, 'WEBP'), (parse_video_url, 'MP4'), (parse_favicon_url, 'ICO')]:
            with self.subTest(extension=extension):
                url = f'https://example.com/file.{extension}?signature=123#preview'
                self.assertEqual(parser(url), {'url': url})
                self.assertIsNone(parser(f'https://example.com/page?file=photo.{extension}'))
                self.assertIsNone(parser(f'https://example.com/file.{extension}.html'))

    def test_parsers_reject_invalid_or_unsafe_urls(self):
        for parser in [
            parse_image_url, parse_video_url, parse_favicon_url, parse_tweet_url, parse_youtube_url, parse_social_url,
        ]:
            for url in [None, '', 'https://[invalid', 'javascript:alert(1)', 'file:///photo.jpg']:
                with self.subTest(parser=parser.__name__, url=url):
                    self.assertIsNone(parser(url))

        self.assertIsNone(parse_youtube_url('https://youtube.com.evil.example/watch?v=qW9Drpr9bgI'))
        self.assertIsNone(parse_youtube_url('https://youtube.com@evil.example/watch?v=qW9Drpr9bgI'))
        self.assertIsNone(parse_tweet_url('https://twitter.com.evil.example/user/status/123'))

    def test_tweets_have_canonical_url(self):
        for host in ['twitter.com', 'www.twitter.com', 'mobile.twitter.com', 'x.com', 'www.x.com']:
            with self.subTest(host=host):
                self.assertEqual(parse_tweet_url(f'https://{host}/user/status/123?s=20'),
                                 {'url': 'https://twitter.com/user/status/123'})

        self.assertIsNone(parse_tweet_url('https://x.com/user/status/not-a-number'))

    def test_image_extraction_preserves_query_parameters(self):
        text = '<a href="https://example.com/photo.webp?a=1&amp;b=2">Image</a>'
        self.assertEqual(find_image_urls(text), ['https://example.com/photo.webp?a=1&b=2'])
        self.assertEqual(find_image_urls('https://example.com/page?image=photo.jpg'), [])

    def test_social_urls_use_fixed_player_hosts(self):
        cases = [
            ("https://www.tiktok.com/@scout2015/video/6718335390845095173", "TikTok", "vertical"),
            ("https://soundcloud.com/artist/track", "SoundCloud", "audio"),
            ("https://www.soundcloud.com/artist/sets/playlist", "SoundCloud", "audio"),
            ("https://open.spotify.com/track/0Lr4kGOYn9l83EjuK6cZFQ", "Spotify", "audio"),
            ("https://open.spotify.com/intl-de/track/0Lr4kGOYn9l83EjuK6cZFQ", "Spotify", "audio"),
        ]

        for url, title, layout in cases:
            with self.subTest(url=url):
                result = parse_social_url(url + "?redirect=https://evil.example")
                self.assertEqual(result["title"], title)
                self.assertEqual(result["layout"], layout)
                self.assertNotIn("evil.example", result["embed_url"])

    def test_unsupported_social_urls_remain_links(self):
        for url in [
            "https://tiktok.com.evil.example/@user/video/123",
            "https://www.tiktok.com/@user/video/not-a-number",
            "https://vm.tiktok.com/shortlink/",
            "https://instagram.com/stories/user/123/",
            "https://vimeo.com/76979871",
            "https://vimeo.com/123/privatehash",
            "https://soundcloud.com/artist",
            "https://soundcloud.com.evil.example/artist/track",
            "https://on.soundcloud.com/shortlink",
            "https://open.spotify.com/user/someone",
        ]:
            with self.subTest(url=url):
                self.assertIsNone(parse_social_url(url))

    def test_only_explicit_youtube_shorts_use_portrait_layout(self):
        self.assertEqual(parse_youtube_url("https://youtube.com/shorts/qW9Drpr9bgI")["layout"], "vertical")
        self.assertEqual(parse_youtube_url("https://youtu.be/qW9Drpr9bgI")["layout"], "video")


class TestMarkdownEmbeds(SimpleTestCase):
    player_urls = (
        ("https://youtube.com/watch?v=qW9Drpr9bgI&t=22s", "www.youtube.com"),
        ("https://www.tiktok.com/@scout2015/video/6718335390845095173", "www.tiktok.com"),
        ("https://soundcloud.com/artist/track", "w.soundcloud.com"),
        ("https://soundcloud.com/artist/sets/playlist", "w.soundcloud.com"),
        ("https://open.spotify.com/track/0Lr4kGOYn9l83EjuK6cZFQ", "open.spotify.com"),
    )

    def test_players_render_from_bare_urls_autolinks_and_image_syntax(self):
        for url, host in self.player_urls:
            for source in (url, f"<{url}>", f"![]({url})"):
                with self.subTest(source=source):
                    document = BeautifulSoup(markdown_text(source), "html.parser")
                    frames = document.find_all("iframe")
                    self.assertEqual(len(frames), 1)
                    self.assertEqual(urlsplit(frames[0]["src"]).hostname, host)
                    self.assertEqual(urlsplit(frames[0]["src"]).scheme, "https")
                    self.assertEqual(frames[0]["referrerpolicy"], "strict-origin-when-cross-origin")
                    self.assertIsNone(document.find("br"))

    def test_youtube_url_variants_render_the_same_video(self):
        for url in (
            "https://www.youtube.com/watch?feature=shared&v=qW9Drpr9bgI",
            "https://m.youtube.com/watch?v=qW9Drpr9bgI",
            "https://music.youtube.com/watch?v=qW9Drpr9bgI",
            "https://youtu.be/qW9Drpr9bgI?si=tracking",
            "https://youtube.com/shorts/qW9Drpr9bgI",
            "https://youtube.com/live/qW9Drpr9bgI",
            "https://youtube.com/embed/qW9Drpr9bgI",
        ):
            with self.subTest(url=url):
                document = BeautifulSoup(markdown_text(url), "html.parser")
                self.assertIsNotNone(document.iframe)
                self.assertEqual(document.iframe["src"], "https://www.youtube.com/embed/qW9Drpr9bgI")

    def test_youtube_preserves_fragment_timestamp(self):
        url = "https://www.youtube.com/embed/qW9Drpr9bgI"
        document = BeautifulSoup(markdown_text(url + "#t=22s"), "html.parser")
        self.assertEqual(document.iframe["src"], url + "?start=22")

    def test_youtube_timestamps_survive_markdown_query_escaping(self):
        for query, seconds in (
            ("t=22s", "22"), ("t=90", "90"), ("t=1h2m3s", "3723"),
            ("start=45&t=10", "45"), ("t=0", "0"), ("t=invalid", None), ("t=-1", None),
        ):
            with self.subTest(query=query):
                url = f"https://youtube.com/watch?v=qW9Drpr9bgI&{query}"
                document = BeautifulSoup(markdown_text(url), "html.parser")
                self.assertIsNotNone(document.iframe)
                params = parse_qs(urlsplit(document.iframe["src"]).query)
                self.assertEqual(params.get("start"), [seconds] if seconds is not None else None)

    def test_youtube_playlists_work_with_and_without_a_video(self):
        playlist = "PL1234567890abcdef"

        for path in ("playlist?", "watch?v=qW9Drpr9bgI&", "embed/videoseries?"):
            with self.subTest(path=path):
                document = BeautifulSoup(markdown_text(f"https://youtube.com/{path}list={playlist}"), "html.parser")
                self.assertIsNotNone(document.iframe)
                params = parse_qs(urlsplit(document.iframe["src"]).query)
                self.assertEqual(params["list"], [playlist])
                self.assertEqual(params["listType"], ["playlist"])

    def test_spotify_resource_types_and_localized_links(self):
        for kind in ("track", "album", "playlist", "artist", "episode", "show"):
            for prefix in ("", "intl-de/"):
                with self.subTest(kind=kind, prefix=prefix):
                    url = f"https://open.spotify.com/{prefix}{kind}/0Lr4kGOYn9l83EjuK6cZFQ?si=tracking"
                    document = BeautifulSoup(markdown_text(url), "html.parser")
                    self.assertIsNotNone(document.iframe)
                    self.assertEqual(
                        document.iframe["src"], f"https://open.spotify.com/embed/{kind}/0Lr4kGOYn9l83EjuK6cZFQ",
                    )

    def test_social_player_parameters_do_not_forward_tracking_or_enable_autoplay(self):
        cases = (
            ("https://soundcloud.com/artist/track", "auto_play", "false"),
            ("https://www.tiktok.com/@scout2015/video/6718335390845095173", "autoplay", "0"),
        )

        for url, autoplay, disabled in cases:
            with self.subTest(url=url):
                source = f"{url}?{autoplay}=1&redirect=https://evil.example"
                document = BeautifulSoup(markdown_text(source), "html.parser")
                self.assertIsNotNone(document.iframe)
                params = parse_qs(urlsplit(document.iframe["src"]).query)
                self.assertEqual(params[autoplay], [disabled])
                self.assertNotIn("evil.example", document.iframe["src"])

                if "soundcloud" in url:
                    self.assertEqual(params["url"], [url])

    def test_images_and_uploaded_videos_keep_their_urls(self):
        for extension, tag in (
            ("jpg", "img"), ("jpeg", "img"), ("gif", "img"), ("PNG", "img"),
            ("webp", "img"), ("svg", "img"), ("mp4", "video"), ("MOV", "video"),
        ):
            url = f"https://example.com/media.{extension}?signature=123&size=full"

            for source in (url, f"![]({url})"):
                with self.subTest(source=source):
                    document = BeautifulSoup(markdown_text(source), "html.parser")
                    media = document.find_all(tag)
                    self.assertEqual(len(media), 1)
                    self.assertEqual(media[0]["src"], url)
                    self.assertIsNone(document.iframe)

    def test_named_links_and_code_do_not_become_players(self):
        for url, host in self.player_urls:
            with self.subTest(url=url):
                document = BeautifulSoup(markdown_text(f"[Watch this]({url})"), "html.parser")
                self.assertIsNone(document.iframe)
                self.assertEqual(document.a["href"], url)

                for source in (f"`{url}`", f"```\n{url}\n```"):
                    document = BeautifulSoup(markdown_text(source), "html.parser")
                    self.assertIsNone(document.iframe)
                    self.assertIsNotNone(document.code)

    def test_unsupported_and_spoofed_urls_remain_links(self):
        for url in (
            "https://vimeo.com/76979871",
            "https://instagram.com/stories/user/123/",
            "https://vm.tiktok.com/shortlink/",
            "https://on.soundcloud.com/shortlink",
            "https://soundcloud.com/artist",
            "https://youtube.com/watch?v=invalid",
            "https://youtube.com.evil.example/watch?v=qW9Drpr9bgI",
            "https://youtube.com@evil.example/watch?v=qW9Drpr9bgI",
            "https://tiktok.com.evil.example/@user/video/123",
            "https://soundcloud.com.evil.example/artist/track",
            "https://open.spotify.com/track/invalid",
            "https://example.com/photo.jpg.html",
            "https://example.com/page?file=photo.jpg",
        ):
            for source in (url, f"![]({url})"):
                with self.subTest(source=source):
                    document = BeautifulSoup(markdown_text(source), "html.parser")
                    self.assertIsNone(document.find(["iframe", "img", "video"]))
                    self.assertEqual(document.a["href"], url)

    def test_embed_captions_and_url_attributes_cannot_inject_html(self):
        title = '<script>alert(1)</script> & "quoted"'

        for url, host in self.player_urls:
            with self.subTest(url=url):
                document = BeautifulSoup(markdown_text(f"![]({url} '{title}')"), "html.parser")
                self.assertEqual(document.figcaption.get_text(), title)
                self.assertIsNone(document.script)
                self.assertEqual(len(document.find_all("iframe")), 1)

        document = BeautifulSoup(markdown_text('![](https://example.com/photo.png?x=%22%20onerror=%22alert%281%29)'),
                                 "html.parser")
        self.assertIsNotNone(document.img)
        self.assertNotIn("onerror", document.img.attrs)

    def test_twitter_and_x_preserve_a_clickable_fallback(self):
        for host in ("twitter.com", "www.twitter.com", "mobile.twitter.com", "x.com", "www.x.com"):
            url = f"https://{host}/user/status/123?s=20"

            with self.subTest(host=host):
                document = BeautifulSoup(markdown_text(url), "html.parser")
                self.assertEqual(document.blockquote.a["href"], "https://twitter.com/user/status/123")
                self.assertIsNotNone(document.find("a", href=url))
                self.assertIsNone(document.script)

    def test_players_fall_back_to_links_in_email_and_telegram(self):
        urls = [url for url, host in self.player_urls] + ["https://youtube.com/playlist?list=PL1234567890abcdef"]

        for url in urls:
            for renderer in (markdown_email, markdown_tg):
                for source in (url, f"![]({url})"):
                    with self.subTest(url=url, renderer=renderer.__name__, source=source):
                        document = BeautifulSoup(renderer(source), "html.parser")
                        self.assertIsNone(document.iframe)
                        self.assertIsNotNone(document.find("a", href=url))

    def test_email_playlist_fallback_escapes_its_label_once(self):
        url = "https://youtube.com/playlist?list=PL1234567890abcdef&index=2"
        document = BeautifulSoup(markdown_email(url), "html.parser")
        self.assertEqual(document.a["href"], url)
        self.assertEqual(document.a.get_text(), url)
        self.assertIsNone(document.iframe)

    def test_link_posts_render_players_without_metadata(self):
        for url, host in self.player_urls:
            with self.subTest(url=url):
                post = SimpleNamespace(url=url, title="Post", metadata={})
                document = BeautifulSoup(link_summary(post), "html.parser")
                markdown = BeautifulSoup(markdown_text(url), "html.parser")
                self.assertIsNotNone(document.iframe)
                self.assertEqual(document.iframe["src"], markdown.iframe["src"])
