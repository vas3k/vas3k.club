# Django modules, pages and JSON resources

## Ownership

A Club feature usually extends a root-level Django app. Small apps such as `rooms` keep `models.py`, `views.py` and `api.py` together. Larger apps such as `posts` split models, forms and views into packages. Follow the local layout and expose model classes through the app’s models package so Django discovers them.

## Adding a module

- Give a new domain an app directory and an `AppConfig` in `apps.py`. Register it in `INSTALLED_APPS` in `club/settings.py`. Add persistence, migrations, templates and tests as the feature requires. Keep database registration and [Godmode](godmode.md) in sync.
- Register named routes beside related resources in `club/urls.py`. Use `reverse()` and `{% url %}`. Place page templates under `templates/<app>/`. Shared page structure comes from `templates/layout.html`.
- Put HTML reads and redirecting POST actions in views. Group JSON resources with their domain routes, use plural collections and end paths in `.json`. A resource can exist independently of an HTML page.
- Keep shared transitions on the model or in the existing domain module. Entry points own transport-specific validation, access and responses. Put scheduled or manual operations in management commands.

## Request and response contract

Session middleware sets the actor. Apply [access checks](identity-and-access.md) and HTTP method restrictions before writes. Scope object lookup to the viewer and paginate lists. Use `select_related` for single relations and batch or prefetch collections for the current page.

Prefer `ModelForm` for edits. Bind the existing instance, declare inputs, labels and widgets explicitly, and keep `Meta` focused on model and fields. Separate initial values from `clean_<field>()`, cross-field `clean()` with `super()`, and persistence. Return bound errors to the form.

Under `@api(...)`, return a dictionary or HTTP response. The decorator serializes dictionaries and translates `Http404` and Club exceptions to API errors. `ExceptionMiddleware` renders the JSON envelope or HTML error page. Preserve callers’ response keys.

## Verify

Check the named route, allowed method, denied actor and persisted result. Trace effects through index updates, queued jobs and any bot or admin entry point that performs the same operation.
