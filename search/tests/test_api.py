from django.test import Client, TestCase

from comments.models import Comment
from posts.models.post import Post
from search.api import MIN_PREFIX_LENGTH, MAX_PREFIX_LENGTH
from search.models import SearchIndex
from tags.models import Tag
from users.models.friends import Friend
from debug.utils_for_tests import create_approved_user, login


class TestSearchApiUsers(TestCase):
    def setUp(self):
        self.viewer = create_approved_user("search_api_viewer")
        self.client = Client()
        login(self.client, self.viewer)

    def test_users_prefix_too_short_returns_empty(self):
        create_approved_user("search_target")

        response = self.client.get("/search/users.json", data={"prefix": "ab"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["users"], [])

    def test_users_prefix_boundary_returns_matches(self):
        matched = create_approved_user("alpha_match")
        create_approved_user("beta_other")

        response = self.client.get("/search/users.json", data={"prefix": matched.slug[:MIN_PREFIX_LENGTH]})

        self.assertEqual(response.status_code, 200)
        slugs = [user["slug"] for user in response.json()["users"]]
        self.assertIn(matched.slug, slugs)

    def test_users_prefix_too_long_returns_empty(self):
        create_approved_user("longprefix_target")

        response = self.client.get("/search/users.json", data={"prefix": "a" * MAX_PREFIX_LENGTH})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["users"], [])

    def test_autocomplete_ranks_names_and_handles_without_a_search_index(self):
        create_approved_user("kateri", full_name="Kate")
        create_approved_user("writer", full_name="Katerina Ivanova")
        create_approved_user("reader", full_name="Ekaterina Petrova")
        create_approved_user("other", full_name="Someone Else", bio="kateri")
        create_approved_user("pending", full_name="Katerina", moderation_status="on_review")

        response = self.client.get("/search/users.json", {"q": "  KaTeRi  "})
        users = response.json()["users"]
        self.assertEqual([user["slug"] for user in users], ["kateri", "writer", "reader"])
        self.assertEqual(set(users[0]), {"slug", "full_name", "avatar"})

        response = self.client.get("/search/users.json", {"q": "@KATERI"})
        self.assertEqual(response.json()["users"][0]["slug"], "kateri")

    def test_autocomplete_matches_cyrillic_name_and_surname_prefixes(self):
        create_approved_user("writer", full_name="Катерина Иванова")
        create_approved_user("reader", full_name="Екатерина Петрова")

        response = self.client.get("/search/users.json", {"q": "кате"})
        self.assertEqual([user["slug"] for user in response.json()["users"]], ["writer", "reader"])
        response = self.client.get("/search/users.json", {"q": "ИВАН"})
        self.assertEqual([user["slug"] for user in response.json()["users"]], ["writer"])

    def test_transliterated_prefixes_prefer_friends_but_not_over_exact_slugs(self):
        create_approved_user("ek", full_name="Someone")
        create_approved_user("anna", full_name="Ekaterina")
        friend = create_approved_user("zoe", full_name="Екатерина")
        Friend.add_friend(self.viewer, friend)
        create_approved_user("nick", full_name="Алексей")

        for query in ("Ек", "eK"):
            response = self.client.get("/search/users.json", {"q": query})
            self.assertEqual([user["slug"] for user in response.json()["users"]], ["ek", "zoe", "anna", "nick"])

    def test_keyboard_layout_both_ways_and_literal_match_first(self):
        create_approved_user("cfif", full_name="Someone")
        create_approved_user("writer", full_name="Саша Петров")
        create_approved_user("reader", full_name="Alexander")
        create_approved_user("other", full_name="Женя")

        for query, expected in (
            ("CfIf", ["cfif", "writer", "reader"]),
            ("фдучфтвук", ["reader", "writer"]),
            (";tyz", ["other"]),
        ):
            users = self.client.get("/search/users.json", {"q": query}).json()["users"]
            self.assertEqual([user["slug"] for user in users], expected)

    def test_aliases_only_expand_complete_names_and_preserve_direct_matches(self):
        create_approved_user("writer", full_name="Саша Петров")
        create_approved_user("reader", full_name="Alexander Smith")
        create_approved_user("other", full_name="Алексей")
        create_approved_user("unrelated", full_name="Александрович")

        for query in ("Саша", "SASHA"):
            users = self.client.get("/search/users.json", {"q": query}).json()["users"]
            self.assertEqual([user["slug"] for user in users], ["writer", "reader"])

        users = self.client.get("/search/users.json", {"q": "Саш"}).json()["users"]
        self.assertEqual([user["slug"] for user in users], ["writer"])

    def test_directory_and_global_search_expand_common_names(self):
        SearchIndex.update_user_index(create_approved_user("writer", full_name="Екатерина Петрова"))

        for query in ("Катя", "Katya", "rfnz"):
            people = self.client.get("/people/", {"query": query}).context["users_paginated"]
            self.assertEqual([user.slug for user in people], ["writer"])
            hits = self.client.get("/search/", {"q": query}).context["results"]
            self.assertEqual([hit.user.slug for hit in hits], ["writer"])

    def test_directory_and_global_search_match_names_in_both_scripts(self):
        for slug, name in (("writer", "Женя"), ("reader", "Zhenya")):
            SearchIndex.update_user_index(create_approved_user(slug, full_name=name))

        for query in ("ZhEn", "жЕн"):
            people = self.client.get("/people/", {"query": query}).context["users_paginated"]
            self.assertCountEqual([user.slug for user in people], ["writer", "reader"])
            hits = self.client.get("/search/", {"q": query}).context["results"]
            self.assertCountEqual([hit.user.slug for hit in hits], ["writer", "reader"])

    def test_quoted_directory_search_still_uses_full_text(self):
        SearchIndex.update_user_index(create_approved_user("writer", full_name="Иван Петров"))
        SearchIndex.update_user_index(create_approved_user("reader", full_name="Ivan Petrov"))
        people = self.client.get("/people/", {"query": '"Иван Петров"'}).context["users_paginated"]
        self.assertEqual([user.slug for user in people], ["writer"])

    def test_users_endpoint_rejects_post(self):
        response = self.client.post("/search/users.json", data={"prefix": "abc"})
        self.assertEqual(response.status_code, 405)


class TestSearchApiTags(TestCase):
    def setUp(self):
        self.viewer = create_approved_user("search_tag_viewer")
        self.client = Client()
        login(self.client, self.viewer)

    def test_tags_filter_by_group_and_prefix(self):
        Tag.objects.create(code="tech_py", name="Python", group=Tag.GROUP_TECH, is_visible=True)
        Tag.objects.create(code="club_py", name="PyClub", group=Tag.GROUP_CLUB, is_visible=True)
        Tag.objects.create(code="hidden_py", name="PyHidden", group=Tag.GROUP_TECH, is_visible=False)

        response = self.client.get("/search/tags.json", data={"group": Tag.GROUP_TECH, "prefix": "Pyt"})

        self.assertEqual(response.status_code, 200)
        codes = [tag["code"] for tag in response.json()["tags"]]
        self.assertEqual(codes, ["tech_py"])

    def test_tags_short_prefix_returns_empty(self):
        Tag.objects.create(code="short_pref", name="Python", group=Tag.GROUP_TECH, is_visible=True)

        response = self.client.get("/search/tags.json", data={"prefix": "py"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["tags"], [])


class TestSearchJson(TestCase):
    def setUp(self):
        self.viewer = create_approved_user("search_json_viewer")
        self.author = create_approved_user("zxqsearchtoken", full_name="ZXQSEARCHTOKEN person")
        self.client = Client()
        login(self.client, self.viewer)

        self.post = Post.objects.create(
            type=Post.TYPE_POST,
            slug="search_json_post",
            title="ZXQSEARCHTOKEN post title",
            text="Текст поста для search json",
            author=self.author,
            moderation_status=Post.MODERATION_APPROVED,
            visibility=Post.VISIBILITY_EVERYWHERE,
            is_public=True,
        )
        SearchIndex.update_post_index(self.post)

        self.intro = Post.objects.create(
            type=Post.TYPE_INTRO,
            slug="search_json_intro",
            title="ZXQSEARCHTOKEN intro",
            text="Интро не должно попадать в поиск по постам",
            author=self.author,
            moderation_status=Post.MODERATION_APPROVED,
            visibility=Post.VISIBILITY_EVERYWHERE,
        )
        SearchIndex.update_post_index(self.intro)

        self.comment = Comment.objects.create(
            post=self.post,
            author=self.author,
            text="ZXQSEARCHTOKEN comment text",
        )
        SearchIndex.update_comment_index(self.comment)

        self.deleted_comment = Comment.objects.create(
            post=self.post,
            author=self.author,
            text="ZXQSEARCHTOKEN deleted comment",
            is_deleted=True,
        )
        SearchIndex.update_comment_index(self.deleted_comment)
        SearchIndex.update_user_index(self.author)

    def test_search_json_requires_auth(self):
        response = Client().get("/search.json", data={"q": "ZXQSEARCHTOKEN"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "api-auth-required")

    def test_search_json_rejects_empty_query(self):
        response = self.client.get("/search.json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["title"], "Пустой запрос")

    def test_search_json_returns_posts_comments_and_users(self):
        response = self.client.get("/search.json", data={"q": "ZXQSEARCHTOKEN"})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["query"], "ZXQSEARCHTOKEN")
        self.assertIsNone(payload["type"])
        self.assertEqual(payload["ordering"], "-rank")
        self.assertEqual(payload["page"], 1)

        by_type = {}
        for item in payload["results"]:
            by_type.setdefault(item["type"], []).append(item)

        post_slugs = [item["post"]["_club"]["slug"] for item in by_type["post"]]
        self.assertIn(self.post.slug, post_slugs)
        self.assertIn(self.intro.slug, post_slugs)
        comment_texts = [item["comment"]["text"] for item in by_type["comment"]]
        self.assertEqual(comment_texts, [self.comment.text])
        self.assertEqual([item["user"]["slug"] for item in by_type["user"]], [self.author.slug])

    def test_search_json_post_type_skips_intros(self):
        response = self.client.get("/search.json", data={"q": "ZXQSEARCHTOKEN", "type": "post"})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["type"], "post")
        slugs = [item["post"]["_club"]["slug"] for item in payload["results"]]
        self.assertEqual(slugs, [self.post.slug])

    def test_posts_resource_cannot_be_overridden_to_search_users(self):
        response = self.client.get("/search/posts.json", {"q": "ZXQSEARCHTOKEN", "type": "user"})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["type"], "post")
        self.assertEqual([item["post"]["_club"]["slug"] for item in payload["results"]], [self.post.slug])

    def test_posts_search_excludes_stale_drafts_and_deleted_posts(self):
        self.post.visibility = Post.VISIBILITY_DRAFT
        self.post.save()

        response = self.client.get("/search/posts.json", {"q": "ZXQSEARCHTOKEN"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["results"], [])

    def test_posts_search_requires_authentication(self):
        response = Client().get("/search/posts.json", {"q": "ZXQSEARCHTOKEN"})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "api-auth-required")
