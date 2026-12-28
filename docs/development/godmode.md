# Godmode administration

## Registry and navigation

Godmode builds the admin sidebar and resolves requests from `ADMIN.groups` in `godmode/config.py`. Each `ClubAdminGroup.models` list contains model registrations and standalone pages in display order. Model and page names are URL identifiers. Keep them unique within each kind across groups.

## Choose a screen

- **Model CRUD.** Register a `ClubAdminModel`. Set `list_fields` for columns and `edit_fields` for the generated form. Empty lists enable automatic selection. `hide_fields` applies to that fallback. Review explicit lists separately for private fields. Use `ClubAdminField.list_template` for custom cells and `widgets` for form inputs.
- **Object action.** Register a `ClubAdminAction` under a stable key in the model’s `actions` dictionary. The edit screen links to `godmode_action` with model name, item ID and action key. GET and POST handlers receive `(request, item, **context)` and return an HTTP response. For a ban, GET renders a form, POST validates it and user helpers apply the ban. [Ban action](../../godmode/actions/user_ban.py)
- **Standalone page.** Use `ClubAdminPage` for work without a single target object. Its `view(request, admin_page)` handles submissions and returns HTML for the shared page layout. See `godmode/pages/invite.py`. Place templates under `templates/godmode/`.

## List filters

Use the displayed columns from `get_list_fields()` for filtering, sorting and the field selector for every role, including God. Search across visible scalar fields only. Never accept ORM paths from request parameters. Review automatic columns when adding model fields.

## Permissions and writes

Keep `@require_auth` on shared admin views. Include `{% csrf_token %}` in internal POST forms. Godmode checks `ADMIN.access_roles` at entry. Model operations check `list_roles`, `create_roles`, `edit_roles` and `delete_roles` separately. Pages and actions use their own `access_roles`. Set action roles explicitly when the operation requires tighter access than the defaults. A model’s edit restriction does not propagate to its actions.

Generic editing calls `admin_model.save_model(request, form)`. Creation calls `form.save()` directly. Keep model hooks with the registration and action effects in the handler. Keep generic dispatch in `godmode/views/main.py` domain-independent. [Registry classes](../../godmode/admin.py)

## Verify

Check direct GET and POST access for allowed and denied roles. Check stored values and side effects for each supported write path, especially when a raw edit and a dedicated action touch the same field.
