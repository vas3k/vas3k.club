# Identity, access and personal data

## Resolve the actor

The Club uses `users.User` and its own sessions. `club.middleware.me` calls `authorized_user_with_session` and attaches `request.me` and `request.my_session`. `authorized_user_with_session` reads the token from cookies or the query string and resolves a cached or stored `Session`. A visitor can have neither. Use the Club decorators under `authn/decorators/`. Django’s `request.user` and `login_required` do not implement this flow.

- HTML views use `require_auth` and the relevant role decorator. `check_user_permissions` handles signed-out visitors, allowed path prefixes and redirects for banned, expired or incomplete accounts. Keep onboarding and renewal routes reachable.
- JSON views use `api()`. A service token acts as the app owner. A bearer token selects the token user. Otherwise the cookie identity can apply. Check required scopes and use the resolved actor even when a browser session is absent.
- Telegram handlers look up a linked Club member from the Telegram identity. A Telegram group role grants no website role by itself.

## CSRF

Django’s `CsrfViewMiddleware` protects browser writes. Include `{% csrf_token %}` in internal POST forms. Use `ClubApi` for same-origin requests and `window.csrfToken` for React forms. Login rotates the token. CSRF failures return HTTP 403 with the Club error page or a JSON error for API and AJAX requests. The API decorator checks CSRF unless a verified service or bearer token supplies the actor. OAuth consent requires CSRF. Token exchange, revocation and provider webhooks authenticate independently. Test with `Client(enforce_csrf_checks=True)`.

## Authorize the operation

Use `get_access_denied_reason` for the shared account checks and the domain’s own predicates for object access. Admission and paid time have separate meanings. Check draft access, public audience, private profiles and room filtering where the resource is read. Repeat authorization on the write endpoint. [Member states](../community/membership-and-profiles.md)

The owner’s app list counts distinct users across all stored OAuth tokens per client, including expired and revoked tokens. Show only the count, never user identities or credentials.

Session settings show the latest unrevoked token per OAuth client from the past 120 days. Mark expired access using the same cutoff as `OAuth2Token.is_expired()`. Revoke all tokens and pending authorization codes for that user and client together. Keep browser sessions, app service tokens and other users’ grants separate.

## Privacy and verification

Scope private notes to the writer. Check serializer fields, rendered props, search, notifications and logs before exposing data. For new stored personal data review `generate_data_archive` in `gdpr/archive.py` and `delete_user_data` in `gdpr/forget.py`. Verify both allowed and denied callers, especially token requests without a session.

## Profile settings

Use one form for profile fields and visibility. Save the profile and synchronize intro visibility in the same transaction after validation. An invalid submission must leave both unchanged. Country and city inputs use prefix search. Countries must match the fixed country list, with flags used only for display. The city selector uses the club map directory for the selected country. Preserve existing city names and allow manual entry for missing cities. Only explicit country or city changes reposition the map. Read stored coordinates in the editor. The public map randomizes approximate locations, so never save its display offset as a user-selected point. Keep precise coordinates when refreshing the map directory.

The onboarding form shares profile fields and the location picker with profile settings. Keep location coordinates optional during signup. Choosing a city uses the approximate directory location unless the member single-clicks the map or uses geolocation. Panning and zooming preserve the pin, including double-clicks with either mouse button. Rejected members can revise their existing intro. The signup form accepts 600–10,000 characters. Both signup and intro editing enforce a 600-character minimum after trimming whitespace. The counter is only a visual aid. Keep native country and city fields usable until React replaces them. On validation errors carry the uploaded avatar across retries with a signed value bound to the profile. Leave member search disabled until admission.
