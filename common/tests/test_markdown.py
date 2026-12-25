from django.test import SimpleTestCase

from common.markdown.markdown import (
    markdown_email,
    markdown_plain,
    markdown_text,
    markdown_tg,
    markdown_tg_rich,
)


class TestMarkdownImageCaption(SimpleTestCase):

    def test_quotes_in_caption_are_escaped_once(self):
        html = markdown_text('![Say "hi" & <b>bye</b>](https://i.vas3k.club/photo.jpg)')

        self.assertIn("<figcaption>Say &quot;hi&quot; &amp; &lt;b&gt;bye&lt;/b&gt;</figcaption>", html)
        self.assertNotIn("&amp;quot;", html)
        self.assertNotIn("<b>", html)

    def test_bold_in_caption_is_rendered_but_plain_in_alt(self):
        html = markdown_text("![Some **bold** words](https://i.vas3k.club/photo.jpg)")

        self.assertIn("<figcaption>Some <strong>bold</strong> words</figcaption>", html)
        self.assertIn('alt="Some bold words"', html)

    def test_mention_in_caption_is_link_but_plain_in_alt(self):
        html = markdown_text("![Taken by @vas3k](https://i.vas3k.club/photo.jpg)")

        self.assertIn('<a href="/user/vas3k/">@vas3k</a></figcaption>', html)
        self.assertIn('alt="Taken by @vas3k"', html)

    def test_quotes_in_email_image_alt_are_escaped_once(self):
        html = markdown_email('![Say "hi"](https://i.vas3k.club/photo.jpg)')

        self.assertIn('alt="Say &quot;hi&quot;"', html)
        self.assertNotIn("&amp;quot;", html)

    def test_bold_in_email_image_alt_is_plain_text(self):
        html = markdown_email("![Some **bold** words](https://i.vas3k.club/photo.jpg)")

        self.assertIn('alt="Some bold words"', html)


class TestMarkdownTables(SimpleTestCase):
    def test_keep_table_source_outside_html(self):
        for table in (
            "| A | B |\n| --- | --- |\n| **bold** | [link](https://example.com) |",
            "A | B\n:--- | ---:\n*italic* | ~~text~~",
        ):
            with self.subTest(table=table):
                self.assertEqual(markdown_plain(table), table)
                self.assertEqual(markdown_tg(table), table)
                self.assertIn("<table>", markdown_text(table))
                self.assertIn("<table>", markdown_email(table))

    def test_telegram_escapes_table_text(self):
        table = "| A |\n| --- |\n| <b> & |"
        self.assertEqual(markdown_plain(table), table)
        self.assertIn("| &lt;b&gt; &amp; |", markdown_tg(table))


class TestMarkdownSpoilers(SimpleTestCase):
    def test_inline_spoiler_at_start_of_line(self):
        source = ">!one!<\n>!two!< end"
        html = markdown_text(source)
        self.assertEqual(html.count('<span class="spoiler"'), 2)
        self.assertNotIn("<details", html)
        self.assertEqual(markdown_plain(source), "one\ntwo end")

    def test_title_is_plain_text_only_on_the_site(self):
        source = ">! # <b> & ответ\n>!\n>! **42**"
        html = markdown_text(source)
        self.assertIn("<summary>&lt;b&gt; &amp; ответ</summary>", html)
        self.assertNotIn("<h1", html)
        self.assertIn("<strong>42</strong>", html)

        for render in (markdown_plain, markdown_tg, markdown_email):
            self.assertEqual(render(source), render("# <b> & ответ\n\n**42**"))

    def test_only_first_line_with_one_hash_sets_the_title(self):
        for source in (">! текст", ">! ## Заголовок", ">! текст\n>! # Заголовок", ">! #\n>! текст"):
            with self.subTest(source=source):
                self.assertIn("<summary>Спойлер</summary>", markdown_text(source))


class TestMarkdownNestedLists(SimpleTestCase):
    def test_editor_indentation_preserves_list_structure(self):
        for source, container, tag in (
            ("1. parent\n\t1. child\n2. next", "ol", "ol"),
            ("> - parent\n>     - child\n> - next", "blockquote", "ul"),
            (">! 1. parent\n>!     1. child\n>! 2. next", "details", "ol"),
        ):
            with self.subTest(source=source):
                html = markdown_text(source)
                self.assertIn(f"<{container}", html)
                self.assertEqual(html.count(f"<{tag}>"), 2)
                self.assertIn("<li>child</li>", html)
                self.assertIn("<li>next</li>", html)
                self.assertNotIn("<pre>", html)


class TestMarkdownTelegramRich(SimpleTestCase):
    def test_media_types_render_as_separate_blocks(self):
        source = (
            "Начало\n"
            "![](https://i.vas3k.club/a.jpg)\n"
            "![Подпись](https://i.vas3k.club/b.webp)\n"
            "![](https://i.vas3k.club/c.gif)\n"
            "![](https://example.com/icon.svg)\n"
            "Конец"
        )
        html = markdown_tg_rich(source)

        self.assertIn("<p>Начало</p>", html)
        self.assertIn('<img src="https://i.vas3k.club/a.jpg"/>', html)
        self.assertIn('<figure><img src="https://i.vas3k.club/b.webp"/><figcaption>Подпись</figcaption></figure>', html)
        self.assertIn('<video src="https://i.vas3k.club/c.gif"></video>', html)
        self.assertIn('<a href="https://example.com/icon.svg">🏞🔗</a>', html)
        self.assertIn("Конец", html)
        self.assertNotIn("<p><img", html)
        self.assertNotIn("<p><video", html)
        self.assertNotIn("<tg-document", html)

    def test_spoilers_and_tables_render_as_rich_html(self):
        source = ">! # Секрет\n>!\n>! текст с >!инлайн!<\n\n| A | B |\n| --- | --- |\n| 1 | 2 |"
        html = markdown_tg_rich(source)

        self.assertIn("<details><summary>Секрет</summary>", html)
        self.assertIn("<tg-spoiler>инлайн</tg-spoiler>", html)
        self.assertIn("<table>", html)
