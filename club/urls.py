from django.conf import settings
from django.contrib.sitemaps.views import sitemap
from django.urls import path, include, re_path
from django.views.generic import RedirectView

from authn.helpers import auth_switch
from authn.views.apps import list_apps, create_app, edit_app, delete_app
from authn.views.auth import login, logout, join
from authn.views.debug import debug_dev_login, debug_random_login, debug_login
from authn.views.email import email_login, email_login_code
from authn.views.openid import openid_authorize, openid_issue_token, openid_revoke_token, \
    openid_well_known_configuration, openid_well_known_jwks
from authn.views.patreon import patreon_sync, patreon_sync_callback
from badges.views import create_badge_for_post, create_badge_for_comment
from clickers.api import api_clicker
from club import features
from comments.api import api_list_post_comments, toggle_comment_vote
from comments.views import create_comment, edit_comment, show_comment, delete_comment_thread, delete_comment, pin_comment
from common.feature_flags import feature_switch
from invites.views import show_invite, list_invites, activate_invite, godmode_generate_invite_code
from landing.views import landing
from godmode.views.main import godmode, godmode_list_model, godmode_edit_model, godmode_delete_model, \
    godmode_create_model, godmode_show_page, godmode_action
from misc.fun import mass_note
from misc.views import stats, network, robots, generate_ical_invite, generate_google_invite, show_achievement, \
    crew, write_to_crew
from payments.views.yookassa import yookassa_webhook, rubles
from rooms.views import redirect_to_room_chat, list_rooms
from rooms.api import toggle_room_subscription, toggle_room_mute
from notifications.views import render_weekly_digest, email_unsubscribe, email_confirm, email_digest_switch
from notifications.api import link_telegram
from notifications.webhooks import webhook_event
from payments.views.common import membership_expired
from invites.api import api_gift_invite_link
from payments.views.stripe import pay, done, stripe_webhook, stop_subscription, stripe_portal
from posts.api import md_show_post, api_show_post, json_feed
from posts.models.post import Post
from posts.rss import NewPostsRss
from posts.user_rss import UserPostsRss
from posts.sitemaps import sitemaps
from posts.api import toggle_post_bookmark, toggle_post_vote, toggle_post_subscription, \
    toggle_post_event_participation
from posts.views.calendar import event_calendar
from posts.views.feed import feed
from posts.views.posts import show_post, show_post_og, edit_post, compose, compose_type, \
    delete_post, unpublish_post, clear_post
from bookmarks.views import bookmarks
from search.views import search
from tickets.views import stripe_ticket_sale_webhook

from users.api import api_profile, api_profile_by_telegram_id, api_profile_tags, api_profile_achievements, \
    api_profile_badges, api_profile_badge, api_users, api_friend, toggle_tag, api_wrapped
from users.views.delete_account import request_delete_account, confirm_delete_account
from users.views.friends import friends
from users.views.messages import on_review, rejected, banned
from users.views.muted import toggle_mute, muted
from users.views.notes import edit_note
from users.views.profile import profile, profile_comments, profile_posts, profile_badges
from users.views.settings import profile_settings, edit_profile, edit_account, edit_notifications, edit_payments, \
    edit_bot, edit_data, request_data, edit_sessions, deactivate_session, deactivate_other_sessions, revoke_app_access
from users.views.intro import intro
from map.api import api_create_map_message, api_upvote_map_message
from map.views import people
from search.api import api_search, api_search_users, api_search_tags

POST_TYPE_RE = r"(?P<post_type>(all|{}))".format("|".join(dict(Post.TYPES).keys()))
ORDERING_RE = r"(?P<ordering>(activity|new|top|top_week|top_month|top_year|hot))(?::(?P<ordering_param>[^/]+))?"
urlpatterns = [
    path("", feature_switch(
        features.PRIVATE_FEED,                  # if private feed is enabled
        yes=auth_switch(yes=feed, no=landing),  # show it only for authorized users
        no=feed,                                # else - show it to everyone
    ), name="index"),

    path("landing", feature_switch(
        features.PRIVATE_FEED,
        yes=RedirectView.as_view(url="/", permanent=False),
        no=landing,
    ), name="landing"),

    path("join/", join, name="join"),
    path("auth/login/", login, name="login"),
    path("auth/logout/", logout, name="logout"),
    path("auth/patreon/", patreon_sync, name="patreon_sync"),
    path("auth/patreon_callback/", patreon_sync_callback, name="patreon_sync_callback"),
    path("auth/email/", email_login, name="email_login"),
    path("auth/email/code/", email_login_code, name="email_login_code"),

    path("auth/openid/authorize", openid_authorize, name="openid_authorize"),
    path("auth/openid/token", openid_issue_token, name="openid_issue_token"),
    path("auth/openid/revoke", openid_revoke_token, name="openid_revoke_token"),

    path("monies/", pay, name="pay"),
    path("monies/done/", done, name="done"),
    path("rubles/", rubles, name="rubles"),
    path("monies/membership_expired/", membership_expired, name="membership_expired"),
    path("monies/subscription/<str:subscription_id>/stop/", stop_subscription, name="stop_subscription"),
    path("monies/stripe/portal/", stripe_portal, name="stripe_portal"),
    path("monies/stripe/webhook/", stripe_webhook, name="stripe_webhook"),
    path("monies/stripe/webhook_tickets/", stripe_ticket_sale_webhook, name="stripe_tickets_webhook"),
    path("monies/yookassa/webhook/", yookassa_webhook, name="yookassa_webhook"),

    path("user/<slug:user_slug>/", profile, name="profile"),
    path("user/me/wrapped/2026.json", api_wrapped, name="api_wrapped"),
    path("users.json", api_users, name="api_users"),
    path("user/<slug:user_slug>.json", api_profile, name="api_profile"),
    path("user/by_telegram_id/<slug:telegram_id>.json", api_profile_by_telegram_id, name="api_profile_by_telegram_id"),
    path("user/<slug:user_slug>/tags.json", api_profile_tags, name="api_profile_tags"),
    path("user/<slug:user_slug>/achievements.json", api_profile_achievements, name="api_profile_achievements"),
    path("user/<slug:user_slug>/badges.json", api_profile_badges, name="api_profile_badges"),
    path("user/<slug:user_slug>.badge.html", api_profile_badge, name="api_profile_badge"),
    path("user/<slug:user_slug>/comments/", profile_comments, name="profile_comments"),
    path("user/<slug:user_slug>/posts/", profile_posts, name="profile_posts"),
    path("user/<slug:user_slug>/badges/", profile_badges, name="profile_badges"),
    path("user/<slug:user_slug>/friends/", friends, name="friends"),
    path("user/<slug:user_slug>/friends.json", api_friend, name="api_friend"),
    path("user/<slug:user_slug>/mute/", toggle_mute, name="toggle_mute"),
    path("user/<slug:user_slug>/muted/", muted, name="muted"),
    path("user/<slug:user_slug>/note/", edit_note, name="edit_note"),

    path("user/<slug:user_slug>/edit/", profile_settings, name="profile_settings"),
    path("user/<slug:user_slug>/edit/profile/", edit_profile, name="edit_profile"),
    path("user/<slug:user_slug>/edit/account/", edit_account, name="edit_account"),
    path("user/<slug:user_slug>/edit/bot/", edit_bot, name="edit_bot"),
    path("user/<slug:user_slug>/edit/notifications/", edit_notifications, name="edit_notifications"),
    path("user/<slug:user_slug>/edit/monies/", edit_payments, name="edit_payments"),
    path("user/<slug:user_slug>/edit/data/", edit_data, name="edit_data"),
    path("user/<slug:user_slug>/edit/data/request/", request_data, name="request_user_data"),
    path("user/<slug:user_slug>/edit/sessions/", edit_sessions, name="edit_sessions"),
    path(
        "user/<slug:user_slug>/edit/sessions/deactivate_others/",
        deactivate_other_sessions,
        name="deactivate_other_sessions",
    ),
    path(
        "user/<slug:user_slug>/edit/sessions/<uuid:session_id>/deactivate/",
        deactivate_session,
        name="deactivate_session",
    ),

    path(
        "user/<slug:user_slug>/edit/sessions/apps/<uuid:app_id>/revoke/",
        revoke_app_access,
        name="revoke_app_access",
    ),

    path("apps/", list_apps, name="apps"),
    path("apps/create/", create_app, name="create_app"),
    path("apps/<slug:app_id>/edit/", edit_app, name="edit_app"),
    path("apps/<slug:app_id>/delete/", delete_app, name="delete_app"),

    path("intro/", intro, name="intro"),
    path("people/", people, name="people"),
    path("map/messages.json", api_create_map_message, name="api_create_map_message"),
    path("map/messages/<uuid:message_id>/votes.json", api_upvote_map_message, name="api_upvote_map_message"),
    path("calendar/", event_calendar, name="event_calendar"),
    path("achievements/", RedirectView.as_view(url="/stats", permanent=True), name="achievements"),
    path("achievements/<slug:achievement_code>/", show_achievement, name="show_achievement"),
    path("stats/", stats, name="stats"),
    path("profile/tags/<str:tag_code>.json", toggle_tag, name="toggle_tag"),
    path("profile/telegram.json", link_telegram, name="link_telegram"),

    path("profile/on_review/", on_review, name="on_review"),
    path("profile/rejected/", rejected, name="rejected"),
    path("profile/banned/", banned, name="banned"),
    path("profile/delete/", request_delete_account, name="request_delete_account"),
    path("profile/delete/confirm/", confirm_delete_account, name="confirm_delete_account"),

    path("create/", compose, name="compose"),
    path("create/<slug:post_type>/", compose_type, name="compose_type"),
    path("post/<slug:post_slug>/unpublish/", unpublish_post, name="unpublish_post"),
    path("post/<slug:post_slug>/clear/", clear_post, name="clear_post"),
    path("post/<slug:post_slug>/delete/", delete_post, name="delete_post"),
    path("post/<slug:post_slug>/edit/", edit_post, name="edit_post"),
    path("post/<slug:post_slug>/votes.json", toggle_post_vote, name="toggle_post_vote"),
    path("post/<slug:post_slug>/bookmarks.json", toggle_post_bookmark, name="toggle_post_bookmark"),
    path("post/<slug:post_slug>/subscriptions.json", toggle_post_subscription, name="toggle_post_subscription"),
    path("post/<slug:post_slug>/participants.json", toggle_post_event_participation, name="toggle_post_event_participation"),
    path("post/<slug:post_slug>/comment/create/", create_comment, name="create_comment"),
    path("post/<slug:post_slug>/comment/<uuid:comment_id>/", show_comment, name="show_comment"),
    path("post/<slug:post_slug>/badge/", create_badge_for_post, name="create_badge_for_post"),

    path("bookmarks/", bookmarks, name="bookmarks"),

    path("search/", search, name="search"),
    path("search.json", api_search, name="api_search"),
    path("search/posts.json", api_search, {"content_type": "post"}, name="api_search_posts"),
    path("search/users.json", api_search_users, name="api_search_users"),
    path("search/tags.json", api_search_tags, name="api_search_tags"),

    path("rooms/", list_rooms, name="list_rooms"),
    path("room/<slug:room_slug>/", feed, name="feed_room"),
    path("room/<slug:room_slug>/chat/", redirect_to_room_chat, name="redirect_to_room_chat"),
    path("room/<slug:room_slug>/subscriptions.json", toggle_room_subscription, name="toggle_room_subscription"),
    path("room/<slug:room_slug>/mutes.json", toggle_room_mute, name="toggle_room_mute"),
    re_path(r"room/(?P<room_slug>[^/]+)/{}/$".format(ORDERING_RE), feed, name="feed_room_ordering"),
    path("label/<slug:label_code>/", feed, name="feed_label"),
    re_path(r"^label/(?P<label_code>[^/]+)/{}/$".format(ORDERING_RE), feed, name="feed_label_ordering"),

    path("invites/", list_invites, name="invites"),
    path("invites.json", api_gift_invite_link, name="api_gift_invite_link"),
    path("invites/generate_invite_code/", godmode_generate_invite_code, name="godmode_generate_invite_code"),
    path("invites/<slug:invite_code>/", show_invite, name="show_invite"),
    path("invites/<slug:invite_code>/activate/", activate_invite, name="activate_invite"),

    path("comment/<uuid:comment_id>/edit/", edit_comment, name="edit_comment"),
    path("comment/<uuid:comment_id>/delete/", delete_comment, name="delete_comment"),
    path("comment/<uuid:comment_id>/pin/", pin_comment, name="pin_comment"),
    path("comment/<uuid:comment_id>/delete_thread/", delete_comment_thread, name="delete_comment_thread"),
    path("comment/<uuid:comment_id>/votes.json", toggle_comment_vote, name="toggle_comment_vote"),
    path("comment/<uuid:comment_id>/badge/", create_badge_for_comment,
         name="create_badge_for_comment"),

    path("notifications/confirm/<uuid:user_id>/<str:secret>/", email_confirm, name="email_confirm"),
    path("notifications/unsubscribe/<uuid:user_id>/<str:secret>/", email_unsubscribe, name="email_unsubscribe"),
    path("notifications/switch/<str:digest_type>/<uuid:user_id>/<str:secret>/", email_digest_switch,
         name="email_digest_switch"),
    path("notifications/renderer/digest/weekly/", render_weekly_digest, name="render_weekly_digest"),
    path("notifications/webhook/<slug:event_type>", webhook_event, name="webhook_event"),

    path("network/", network, name="network"),
    path("network/chat/<slug:chat_id>/", RedirectView.as_view(url="/room/%(chat_id)s/chat/", permanent=True),
         name="network_chat"),
    path("crew/", crew, name="crew"),
    path("crew/write/<slug:crew>/", write_to_crew, name="write_to_crew"),
    path("clickers/<str:clicker_id>.json", api_clicker, name="api_clicker"),

    # admin features
    path("godmode/", godmode, name="godmode_settings"),
    path("godmode/dev_login/", debug_dev_login, name="debug_dev_login"),
    path("godmode/random_login/", debug_random_login, name="debug_random_login"),
    path("godmode/login/<str:user_slug>/", debug_login, name="debug_login"),
    path("godmode/page/<slug:page_name>/", godmode_show_page, name="godmode_show_page"),
    path("godmode/<slug:model_name>/", godmode_list_model, name="godmode_list_model"),
    path("godmode/<slug:model_name>/create/", godmode_create_model, name="godmode_create_model"),
    path("godmode/<slug:model_name>/<str:item_id>/edit/", godmode_edit_model, name="godmode_edit_model"),
    path("godmode/<slug:model_name>/<str:item_id>/delete/", godmode_delete_model, name="godmode_delete_model"),
    path("godmode/<slug:model_name>/<str:item_id>/action/<str:action_code>/", godmode_action, name="godmode_action"),

    # misc
    path("misc/calendar/ical", generate_ical_invite, name="generate_ical_invite"),
    path("misc/calendar/google", generate_google_invite, name="generate_google_invite"),
    path("misc/mass_note/", mass_note, name="mass_note"),

    # feeds
    path("sitemap.xml", sitemap, {"sitemaps": sitemaps}, name="sitemap"),
    path("posts.rss", NewPostsRss(), name="rss"),
    path("user/<slug:user_slug>/posts.rss", UserPostsRss(), name="user_rss"),
    path("feed.json", json_feed, name="json_feed"),
    re_path(r"^{}/{}/feed.json$".format(POST_TYPE_RE, ORDERING_RE), json_feed, name="json_feed_ordering"),

    path(".well-known/openid-configuration", openid_well_known_configuration, name="openid_well_known_configuration"),
    path(".well-known/jwks.json", openid_well_known_jwks, name="openid_well_known_jwks"),
    path("robots.txt", robots, name="robots"),

    # keep these guys at the bottom
    re_path(r"^{}/$".format(POST_TYPE_RE), feed, name="feed_type"),
    re_path(r"^{}/{}/$".format(POST_TYPE_RE, ORDERING_RE), feed, name="feed_ordering"),
    path("<slug:post_type>/<slug:post_slug>/og/", show_post_og, name="show_post_og"),
    path("<slug:post_type>/<slug:post_slug>/", show_post, name="show_post"),
    path("<slug:post_type>/<slug:post_slug>.md", md_show_post, name="md_show_post"),
    path("<slug:post_type>/<slug:post_slug>.json", api_show_post, name="api_show_post"),
    path("<slug:post_type>/<slug:post_slug>/comments.json", api_list_post_comments, name="api_list_post_comments"),
]

if settings.DEBUG:
    import debug_toolbar
    urlpatterns = [path("__debug__/", include(debug_toolbar.urls))] + urlpatterns

# According to django doc: https://docs.djangoproject.com/en/3.1/topics/testing/overview/#other-test-conditions
# Regardless of the value of the DEBUG setting in your configuration file, all Django tests run with DEBUG=False
# so we use separate special var instead of settings.DEBUG
if settings.TESTS_RUN:
    from debug.api import api_me
    urlpatterns.insert(0, path("debug/me.json", api_me, name="debug_api_me"))
