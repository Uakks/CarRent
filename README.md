# CarRent

Backend service for a car rental platform built with **Django** and **Django REST Framework**, following the architectural standards from **Lectures 1–13** (based on the reference `crm-django` project) and the **14-model** CarRent domain schema.

---

## Core Course Requirements

The API follows these course conventions:

1. **ViewSets:** Project routes use DRF ViewSets and router registration. SimpleJWT provides the standard token endpoints.
2. **Owner Permissions:** Object-level `Owner` permission classes (`IsUserOwner`, `IsPaymentOwner`, `IsRefundOwner`, `IsReviewOwner`, etc.) ensure users can only view/modify/delete resources they own, enforced via `self.check_object_permissions(request, obj)`.
3. **Versioned resource endpoints:** Domain resources use `/api/<app>/v1/` routes where configured. Accounts and tokens use their existing `/api/users/` and `/api/token/` paths.
4. **Languages (English Default):** Multilingual support for `en`, `ru`, and `kk` with **English (`LANGUAGE_CODE = "en"`)** as the default language across the API, user profiles, and admin panel.

---

## Tech Stack

- **Python 3.12+**
- **Django** & **Django REST Framework**
- **JWT Authentication:** `djangorestframework-simplejwt` (`Authorization: JWT <access_token>`)
- **Redis** (`django-redis`, `django-ratelimit`) — caching, rate limiting (`429` + `Retry-After`), Pub/Sub, Celery broker & result backend
- **Celery + Celery Beat** — background tasks, retries & fallbacks, workflows (`chain`, `group`, `chord`), `crontab` schedules
- **Django Debug Toolbar** — SQL query profiling in local development
- **python-decouple** — environment-based configuration via `.env`
- **SQLite** (local development) / **PostgreSQL** (production)
- **GNU gettext (i18n / l10n)** — multilingual support for `en`, `ru`, and `kk` (including `ngettext` and `i18n_patterns`)

---

## Architectural Standards (Lectures 1–13)

### 1. Configuration & Environments (Lecture 2)
Settings are structured in layers:
```text
.env  ──>  CarRent/conf.py  ──>  CarRent/base.py  ──>  CarRent/env/local.py
                                                  ├──> CarRent/env/prod.py
                                                  └──> CarRent/env/test.py
```
- `CarRent/conf.py` — secrets and environment variables from `.env` plus third-party library config (`REST_FRAMEWORK`, `SIMPLE_JWT`).
- `CarRent/base.py` — shared Django settings (`DJANGO_AND_THIRD_PARTY_APPS + PROJECT_APPS`, Redis, Celery, i18n).
- `manage.py`, `wsgi.py`, `asgi.py`, and `celery.py` select the active environment via `CRM_ENV_ID`.
- All domain apps live under `apps/` and are registered using full config paths (`apps.<app>.apps.<App>Config`).
- The admin panel URL is hidden via `CRM_ADMIN_URL` (must end with `/`) and wrapped in `i18n_patterns`.

### 2. Models & Database Design (Lecture 4)
- Abstract base models in `apps/abstracts/models.py`: `TimestampedModel` / `UUIDModel` (`created_at`, `updated_at`, `deleted_at`, soft delete in `delete()`).
- Field length and precision constants are declared at the model class level (`TITLE_MAX_LEN`, `AMOUNT_MAX_DIGITS`, etc.).
- Monetary fields always use `DecimalField` (never `FloatField`).
- Foreign keys define explicit deletion behavior and reverse relation names.
- Enums use `TextChoices`; database-level rules are enforced via `Meta.constraints` (`UniqueConstraint`, including conditional `condition=Q(deleted_at__isnull=True)`, `CheckConstraint`) and `Meta.indexes`.
- Custom user model `CustomUser` (`AbstractBaseUser` + `PermissionsMixin` + `UUIDModel`): email-based login (`USERNAME_FIELD = "email"`), `CustomUserManager`; referenced across apps via `settings.AUTH_USER_MODEL` / `get_user_model()`.
- Every model implements `__str__()`.

### 3. Admin Panel (Lecture 5)
- Registered with `@register(...)`, configured with `list_display`, `list_display_links`, `list_filter`, `search_fields`, `list_per_page`, `fieldsets`, `readonly_fields`, `get_readonly_fields()`, `filter_horizontal`, and `inlines` (`TabularInline`).
- Reusable `ArchivedFilter` and archive/restore actions in `apps/abstracts/admin.py`.
- Custom `ModelForm` classes (`forms.py`) with `clean_<field>()` and `clean()` validation.
- HTML rendering in admin columns uses `format_html()` exclusively (never `mark_safe()` with user-supplied data).
- Bulk hard-deletion via `"Delete selected"` is disabled for soft-deletable models; custom bulk actions use `@action(description=gettext_lazy(...), permissions=("change",))` with `ngettext`.

### 4. Management Commands (Lecture 6)
- Located in `apps/<app>/management/commands/` (`class Command(BaseCommand)`): CLI arguments via `add_arguments()`, output via `self.stdout.write()` + `self.style`, errors via `CommandError`, and `--verbosity` support.
- Bulk data generation avoids queries inside loops: preload existing unique keys into a `set`, hash passwords once with `make_password()`, and insert via `bulk_create(batch_size=500)`.

### 5. REST API, Pure ViewSets, Mixins, Decorators, JWT & Owner Permissions (Lectures 9–10)
- Dedicated serializers per action: `BaseSerializer` → `ListSerializer`, `DetailSerializer`, `CreateSerializer` (`write_only=True` password + `validate_password`), `UpdateSerializer`.
- `DRFResponseMixin` (`apps/abstracts/mixins.py`) + decorators in `apps/abstracts/decorators.py`:
  - `@find_queryset_object_by_query_pk` — object lookup with consistent `400`/`404` responses.
  - `@validate_serializer_data` — validates `request.data` / `request.query_params` (`partial=True` for `PATCH`).
  - Decorator order from top to bottom: `@action` → `@throttle` → `@find_queryset_object_by_query_pk` → `@validate_serializer_data`.
- API versioning (`v1/`) using `DefaultRouter(trailing_slash=False)`.
- Soft-deleted rows (`deleted_at__isnull=True`) are excluded from all API queries and login checks.
- **Simple JWT** authentication (`AUTH_HEADER_TYPES = ("JWT",)`), with `/api/token/`, `/api/token/refresh/`, and `/api/token/verify/`.
- **Owner-based object permissions** (`BasePermission`) enforced via explicit `self.check_object_permissions(request, obj)` so only the resource owner (or admin where applicable) can access, update, or delete protected objects.

### 6. Redis: Cache, Rate Limiting & Pub/Sub (Lecture 11)
- Caching via `django-redis` (`CACHES["default"]`), colon-separated cache keys (including page, language, and filters), `if data is None:` checks, and cache invalidation (`cache.delete` / `cache.delete_pattern`) on create, update, and delete.
- Rate limiting via `django-ratelimit` and `@throttle(rate="5/m", key="user_or_ip")` returning `429 Too Many Requests` with the `Retry-After` header and `retry_after` payload field.
- **Redis Pub/Sub** publishes rental and matching events. **Redis OTP** stores expiring sign-in challenges and consumes verified codes atomically.

### 7. Celery: Background Tasks, Periodic Schedules & Workflows (Lecture 12)
- Configured in `CarRent/celery.py` and imported in `CarRent/__init__.py`; Redis serves as the broker and tasks ignore results.
- Tasks are defined with `@shared_task(name=...)` in `apps/<app>/tasks.py` and receive **IDs only** (never model instances).
- Tasks triggered inside database transactions use `transaction.on_commit(lambda: task.delay(...))`.
- Tasks that call external services can retry using Celery backoff or `self.retry(...)`.
- Periodic tasks run via **Celery Beat** (`crontab(...)`); run strictly **one** beat instance and keep `celerybeat-schedule*` in `.gitignore`.
- Pending review translations use a Celery `group`.

### 8. Pagination & Internationalization (Lecture 13)
- Three paginators in `apps/abstracts/paginators.py` (always paired with explicit `order_by()` and `max_page_size`):
  - `CustomPageNumberPagination` (`?page=2&page_size=20` → `count`, `pages`, `page`, `next`, `previous`, `results`) — for catalogues and lists.
  - `CustomLimitOffsetPagination` (`?limit=10&offset=20`) — for offset-based tables.
  - `CustomCursorPagination` (`?cursor=...`, `ordering = "-id"` / `"-created_at"`) — for feeds, payment history, and reviews (single SQL query, no `OFFSET` or `COUNT(*)`).
- Supported languages: **`en` (English — default, `LANGUAGE_CODE = "en"`)**, `ru` (Russian), and `kk` (Kazakh — code is **`kk`**, not `kz`).
- API language uses the Redis-cached profile preference for signed-in users, then Django's request language negotiation. English is the fallback. The translated admin routes honor their URL language prefix.
- Use `gettext`, `gettext_lazy`, and `ngettext` for user-facing messages. Email tasks use the recipient's profile language.
- Keep the `.po` and compiled `.mo` files together so translations load immediately.

---

## Project Structure

```text
CarRent/
├── CarRent/
│   ├── __init__.py             # Loads celery_app on Django startup
│   ├── base.py                 # Shared settings: apps, middleware, Redis, Celery, i18n
│   ├── conf.py                 # .env config, REST_FRAMEWORK, SIMPLE_JWT
│   ├── celery.py               # Celery app & beat_schedule
│   ├── urls.py                 # API routes, /api/token/*, debug_toolbar, i18n_patterns for admin
│   └── env/
│       ├── local.py            # DEBUG=True, SQLite, console email, SQL logging, INTERNAL_IPS
│       ├── prod.py             # DEBUG=False, PostgreSQL
│       └── test.py             # LocMemCache, eager Celery
├── apps/
│   ├── abstracts/              # Models, admin helpers, API utilities, locale and throttling
│   ├── users/                  # CustomUser, JWT, Redis OTP, permissions and tasks
│   ├── categories/             # Category (en/ru/kk)
│   ├── cars/                   # Brand, CarModel, City, Car, CarPhoto, AvailabilityBlock
│   ├── orders/                 # RentalOrder
│   ├── payments/               # Payment, Refund, permissions, serializers, views, urls, tasks, tests
│   ├── reviews/                # Review (en/ru/kk), permissions, serializers, views, urls, tasks, tests
│   ├── favourites/             # Favourite
│   └── matching/               # MatchingPreference
├── locale/                     # locale/{ru,kk}/LC_MESSAGES/django.po
├── compose.yaml                # Docker Compose (Redis)
├── manage.py
└── requirements.txt
```

---

## Domain Model (14 Entities)

```mermaid
erDiagram
    BRAND ||--o{ CAR_MODEL : makes
    CAR_MODEL ||--o{ CAR : identifies
    CITY ||--o{ CAR : locates
    CATEGORY ||--o{ CAR : classifies
    CUSTOM_USER ||--o{ CAR : owns
    CAR ||--o{ CAR_PHOTO : displays
    CAR ||--o{ AVAILABILITY_BLOCK : has
    CAR ||--o{ RENTAL_ORDER : booked_in
    CUSTOM_USER ||--o{ RENTAL_ORDER : places
    RENTAL_ORDER ||--o{ PAYMENT : receives
    PAYMENT ||--o{ REFUND : receives
    RENTAL_ORDER ||--o| REVIEW : receives
    CUSTOM_USER ||--o{ FAVOURITE : saves
    CAR ||--o{ FAVOURITE : appears_in
    CUSTOM_USER ||--o{ MATCHING_PREFERENCE : saves
    BRAND o|--o{ MATCHING_PREFERENCE : filters
    CATEGORY o|--o{ MATCHING_PREFERENCE : filters
    CITY o|--o{ MATCHING_PREFERENCE : filters
    CUSTOM_USER }o--o{ DJANGO_AUTH_GROUP : belongs_to
```

| App | Models | Description |
|---|---|---|
| `users` | `CustomUser` | Users (email login, `preferred_language`, phone, roles) |
| `categories` | `Category` | Car categories with localized fields (`name_en/ru/kk`, `description_en/ru/kk`) |
| `cars` | `Brand`, `CarModel`, `City`, `Car`, `CarPhoto`, `AvailabilityBlock` | Lookups, car listings, photo gallery, and availability blocks |
| `orders` | `RentalOrder` | Rental bookings: dates, `billable_days`, `price_per_day`, `total_amount`, statuses, `hold_expires_at` |
| `payments` | `Payment`, `Refund` | Order payments and refunds with `idempotency_key`, provider tracking, statuses, and amount `CheckConstraint`s |
| `reviews` | `Review` | Rating `1..5` (1-to-1 with a completed `RentalOrder`), `original_language`, and `comment_en/ru/kk` |
| `favourites` | `Favourite` | User favourite cars (`unique(user, car)`) |
| `matching` | `MatchingPreference` | Saved search filters (`unique(user, name)`) |

---

## Core API Endpoints

Authenticated requests must include `Authorization: JWT <access_token>` (unauthenticated requests can pass `Accept-Language: ru|kk|en`).

| Group | Prefix | Endpoints & Pagination |
|---|---|---|
| **JWT Auth** | `/api/token/` | `POST /api/token/`, `POST /api/token/refresh/`, `POST /api/token/verify/` |
| **Users** | `/api/users/` | `POST /api/users/` to register, `GET/PATCH me/`, paginated admin list and user detail |
| **Email OTP** | `/api/users/otp/` | `POST request/` with `email`, then `POST verify/` with `email` and `code`. Returns the JWT pair on verification. |
| **Catalog** | `/api/cars/v1/`, `/api/categories/v1/` | Car & category listings with filtering, caching, and `PageNumber` |
| **Orders** | `/api/orders/v1/` | Create rental booking (`RentalOrder`), list own orders (`PageNumber`), status transitions |
| **Payments** | `/api/payments/v1/` | `GET/POST /payments` (`Cursor`), `GET /payments/{id}`, `POST /payments/{id}/pay` (atomically marks paid & updates order) |
| **Refunds** | `/api/payments/v1/` | `GET/POST /refunds` (`Cursor`), `GET /refunds/{id}` (validates total refunded amount ≤ payment amount) |
| **Reviews** | `/api/reviews/v1/` | `GET /reviews` (public, `Cursor`, filters `?car=`, `?order=`, `?rating=`), `POST/PATCH/DELETE` (renter of completed order only) |
| **Favourites & Matching** | `/api/favourites/v1/`, `/api/matching/v1/` | Manage favourites and saved matching preferences |

---

## Quick Start

### 1. Virtual Environment & Dependencies

```bash
git clone <repository-url>
cd CarRent
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Environment Variables (`.env`)

Create a `.env` file in the project root (excluded from Git):

```env
CRM_SECRET_KEY=replace-with-a-long-random-secret-key
CRM_ENV_ID=local
CRM_ADMIN_URL=custom_admin/

# Redis & Celery
CRM_REDIS_CACHE_URL=redis://127.0.0.1:6379/1
CRM_CELERY_BROKER_URL=redis://127.0.0.1:6379/0

# Optional: Google Translate API for automatic review translations
CRM_TRANSLATION_API_KEY=

# Email (prints to console locally)
CRM_EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
CRM_FROM_EMAIL=CarRent <noreply@carrent.local>
```

The `prod` environment uses PostgreSQL 15 or newer and SMTP. Set `CRM_ALLOWED_HOSTS`,
`CRM_POSTGRES_DB`, `CRM_POSTGRES_USER`, `CRM_POSTGRES_PASSWORD`,
`CRM_POSTGRES_HOST`, `CRM_POSTGRES_PORT`, and your SMTP settings.

### 3. Start Redis (Docker)

```bash
docker compose up -d
# Verify:
docker compose exec redis redis-cli ping   # PONG
```

### 4. Migrations, Translations & Superuser

```bash
python manage.py migrate
python manage.py compilemessages --ignore=.venv
python manage.py createsuperuser
python manage.py seed_demo
```

`seed_demo` creates a connected example across all 14 domain models. Run
`python manage.py changepassword demo-renter@carrent.example` to enable password
login for the demo renter.

### 5. Run Services (3 Terminals)

```bash
# Terminal 1 — Django server
python manage.py runserver

# Terminal 2 — Celery worker (Windows: add --pool=threads --concurrency=4 or --pool=solo)
celery -A CarRent worker --loglevel=info --concurrency=4

# Terminal 3 — Celery Beat (run strictly one instance!)
celery -A CarRent beat --loglevel=info
```

Admin panel with language prefix in the URL:
- `http://127.0.0.1:8000/custom_admin/` (English)
- `http://127.0.0.1:8000/ru/custom_admin/`
- `http://127.0.0.1:8000/kk/custom_admin/`

---

## Testing & Internationalization

```bash
# Run full test suite (LocMemCache, synchronous Celery)
python manage.py test --settings=CarRent.env.test

# Run tests for specific apps
python manage.py test apps.payments apps.reviews --settings=CarRent.env.test

# Check Python style and function annotations
ruff check

# Extract and compile translation files (requires GNU gettext)
python manage.py makemessages -l ru -l kk --ignore=.venv
python manage.py compilemessages --ignore=.venv
```

---

## Periodic Celery Beat Tasks

Configured in `CarRent/base.py` / `CarRent/celery.py`:
- `orders.expire_holds` — expire timed-out rental holds (every minute)
- `payments.process_pending_refunds` — process pending refunds (every 5 minutes)
- `apps.favourites.tasks.refresh_favourite_availability` — refresh availability of favourited cars (every 5 minutes)
- `apps.cars.tasks.refresh_car_summaries` — refresh car rating and summary caches (every 10 minutes)
- `apps.categories.tasks.refresh_all_category_statistics` — refresh category stats (every 10 minutes)
- `apps.matching.tasks.refresh_saved_matches` — refresh saved matching preferences (every 10 minutes)
- `apps.reviews.tasks.translate_pending_reviews` — translate pending review comments into `en`/`ru`/`kk` (hourly)
- `apps.users.tasks.clear_expired_sessions` — clear expired Django sessions (daily)
