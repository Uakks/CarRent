# CarRent

Backend-сервис платформы аренды автомобилей на **Django** и **Django REST Framework**, разработанный по архитектуре и требованиям курса **Lectures 1–13** (на базе эталонного проекта `crm-django`) и доменной схеме CarRent из **14 моделей**.

---

## Стек технологий

- **Python 3.12+**
- **Django** & **Django REST Framework**
- **JWT-аутентификация:** `djangorestframework-simplejwt` (`Authorization: JWT <access_token>`)
- **Redis** (`django-redis`, `django-ratelimit`) — кэширование, rate limiting (`429` + `Retry-After`), Pub/Sub, брокер и result backend для Celery
- **Celery + Celery Beat** — фоновые задачи, ретраи/fallback, workflows (`chain`, `group`, `chord`), расписание `crontab`
- **Django Debug Toolbar** — отладка SQL-запросов в локальной среде
- **python-decouple** — конфигурация окружений через `.env`
- **SQLite** (локальная разработка) / **PostgreSQL** (production)
- **GNU gettext (i18n / l10n)** — поддержка `en`, `ru`, `kk` (включая `ngettext` и `i18n_patterns`)

---

## Архитектурные стандарты (Lectures 1–13)

### 1. Конфигурация и окружения (Lecture 2)
Настройки разделены по слоям:
```text
.env  ──>  CarRent/conf.py  ──>  CarRent/base.py  ──>  CarRent/env/local.py
                                                  ├──> CarRent/env/prod.py
                                                  └──> CarRent/env/test.py
```
- `CarRent/conf.py` — секреты и переменные из `.env` + настройки сторонних библиотек (`REST_FRAMEWORK`, `SIMPLE_JWT`).
- `CarRent/base.py` — общие настройки Django (`DJANGO_AND_THIRD_PARTY_APPS + PROJECT_APPS`, Redis, Celery, i18n).
- Выбор окружения в `manage.py`, `wsgi.py`, `asgi.py` и `celery.py` происходит через `CRM_ENV_ID` (`assert ENV_ID`).
- Все приложения лежат в `apps/` и регистрируются полным путём (`apps.<app>.apps.<App>Config`).
- Админ-панель скрыта за переменной `CRM_ADMIN_URL` (обязательно со слэшем `/` в конце) и обёрнута в `i18n_patterns`.

### 2. Модели и БД (Lecture 4)
- Базовые абстрактные модели в `apps/abstracts/models.py`: `TimestampedModel` / `UUIDModel` (`created_at`, `updated_at`, `deleted_at`, soft delete в `delete()`).
- Константы длин и ограничений выносятся на уровень класса модели (`TITLE_MAX_LEN`, `AMOUNT_MAX_DIGITS` и т.д.).
- Для денег используется только `DecimalField` (никогда `FloatField`).
- Связи защищены `on_delete=PROTECT`; при нескольких FK на одну модель обязательно задаётся `related_name`.
- Перечисления — через `TextChoices`; ограничения БД — через `Meta.constraints` (`UniqueConstraint`, включая условные `condition=Q(deleted_at__isnull=True)`, `CheckConstraint`) и `Meta.indexes`.
- Кастомный пользователь `CustomUser` (`AbstractBaseUser` + `PermissionsMixin` + `UUIDModel`): вход по `email` (`USERNAME_FIELD = "email"`), менеджер `CustomUserManager`; ссылки из других моделей — через `settings.AUTH_USER_MODEL` / `get_user_model()`.
- У каждой модели реализован `__str__()`.

### 3. Админ-панель (Lecture 5)
- Регистрация через `@register(...)`, настроенные `list_display`, `list_display_links`, `list_filter`, `search_fields`, `list_per_page`, `fieldsets`, `readonly_fields`, `get_readonly_fields()`, `filter_horizontal`, `inlines` (`TabularInline`).
- Переиспользуемый фильтр `IsDeletedListFilter(SimpleListFilter)` в `apps/abstracts/filters.py` для всех моделей с soft delete.
- Кастомные формы `ModelForm` (`forms.py`) с валидацией `clean_<field>()` и `clean()`.
- HTML в колонках — только через `format_html()` (не `mark_safe()` с пользовательскими данными).
- Защита от жёсткого удаления через массовое действие `"Delete selected"`, а для кастомных действий — `@action(description=gettext_lazy(...), permissions=("change",))` с `ngettext`.

### 4. Management-команды (Lecture 6)
- Команды в `apps/<app>/management/commands/` (`class Command(BaseCommand)`): аргументы через `add_arguments()`, вывод через `self.stdout.write()` + `self.style`, ошибки через `CommandError`, поддержка `--verbosity`.
- При массовой генерации данных: **никаких SQL-запросов в цикле** (загрузка существующих ключей в `set` один раз, хэширование пароля один раз через `make_password()`, сохранение через `bulk_create(batch_size=500)`).

### 5. REST API, миксины, декораторы, JWT и права (Lectures 9–10)
- Раздельные сериализаторы по назначению: `BaseSerializer` → `ListSerializer`, `DetailSerializer`, `CreateSerializer` (с `write_only=True` для пароля и `validate_password`), `UpdateSerializer`.
- `ViewSet` + `DRFResponseMixin` (`apps/abstracts/mixins.py`) + декораторы в `apps/abstracts/decorators.py`:
  - `@find_queryset_object_by_query_pk` — поиск объекта и единые ответы `400`/`404`.
  - `@validate_serializer_data` — валидация `request.data` / `request.query_params` (`partial=True` для `PATCH`).
  - Порядок декораторов сверху вниз: `@action` → `@throttle` → `@find_queryset_object_by_query_pk` → `@validate_serializer_data`.
- Версионирование маршрутов `v1/` через `DefaultRouter(trailing_slash=False)`.
- Во всех выборках и при логине исключаются мягко удалённые записи (`deleted_at__isnull=True`).
- Аутентификация через **Simple JWT** (`AUTH_HEADER_TYPES = ("JWT",)`), эндпоинты `/api/token/`, `/api/token/refresh/`, `/api/token/verify/`.
- Объектные права (`BasePermission`) с явным вызовом `self.check_object_permissions(request, obj)`.

### 6. Redis: кэш, rate limit и Pub/Sub (Lecture 11)
- Кэш через `django-redis` (`CACHES["default"]`), ключи с разделителем `:` (включают страницу, язык и фильтры), проверка `if data is None:`, обязательная инвалидация (`cache.delete` / `cache.delete_pattern`) при создании, обновлении и удалении.
- Ограничение частоты запросов через `django-ratelimit` и декоратор `@throttle(rate="5/m", key="user_or_ip")` с ответом `429 Too Many Requests`, заголовком `Retry-After` и полем `retry_after` в теле.
- **Redis Pub/Sub** (`get_redis_connection("default").publish(...)` + management-команда подписчика) — для real-time событий (новые регистрации, заказы, оплаты).

### 7. Celery: фоновые, периодические задачи и workflows (Lecture 12)
- Инициализация в `CarRent/celery.py` и импорт в `CarRent/__init__.py`; брокер и result backend — Redis, сериализация — JSON.
- Задачи оформляются через `@shared_task(name=...)` в `apps/<app>/tasks.py`. В аргументы передаются **только ID** (не объекты моделей!).
- Вызов из транзакций — через `transaction.on_commit(lambda: task.delay(...))`.
- Обработка сбоев: `autoretry_for` + `retry_backoff` + `max_retries` или ручной `bind=True` с `self.retry(countdown=...)` и fallback (сохранение в Redis / базовый класс `LoggedTask` с `on_failure`).
- Периодические задачи через **Celery Beat** (`crontab(...)`); запускается строго **один** экземпляр beat, `celerybeat-schedule*` добавлен в `.gitignore`.
- Сложные сценарии строятся через `chain`, `group`, `chord` и errback `.on_error(...)`.

### 8. Пагинация и локализация i18n (Lecture 13)
- Три пагинатора в `apps/abstracts/paginators.py` (всегда с явным `order_by()` и `max_page_size`):
  - `CustomPageNumberPagination` (`?page=2&page_size=20` → `count`, `pages`, `page`, `next`, `previous`, `results`) — для каталогов и списков.
  - `CustomLimitOffsetPagination` (`?limit=10&offset=20`) — для табличных выборок.
  - `CustomCursorPagination` (`?cursor=...`, `ordering = "-id"` / `"-created_at"`) — для лент, истории платежей и отзывов (1 SQL-запрос, без `OFFSET` и `COUNT(*)`).
- Языки: `en`, `ru`, `kk` (код казахского — **`kk`**, не `kz`).
- Приоритет выбора языка для API: `preferred_language` из профиля (кэшируется в Redis на 24 часа через `PreferredLanguageCacheAccessor`, считывается в `UserLanguageMiddleware` сразу после `LocaleMiddleware`) → заголовок `Accept-Language` → `LANGUAGE_CODE`.
- В методах — `gettext(...)`, в теле классов и константах — `gettext_lazy(...)`, параметры — только через `%(name)s` (без f-strings!), множественное число — через `ngettext(...)` (4 формы для `ru`, 2 для `kk`).
- В Celery-задачах без HTTP-запроса язык включается через `with translation.override(user.preferred_language):`.
- В Git коммитятся `.po`, а `*.mo` добавлены в `.gitignore`.

---

## Структура проекта

```text
CarRent/
├── CarRent/
│   ├── __init__.py             # Импорт celery_app при старте Django
│   ├── base.py                 # Базовые настройки: apps, middleware, Redis, Celery, i18n
│   ├── conf.py                 # .env, REST_FRAMEWORK, SIMPLE_JWT
│   ├── celery.py               # Celery app + beat_schedule
│   ├── urls.py                 # API-роуты, /api/token/*, debug_toolbar, i18n_patterns для admin
│   └── env/
│       ├── local.py            # DEBUG=True, SQLite, console email, SQL logging, INTERNAL_IPS
│       ├── prod.py             # DEBUG=False, PostgreSQL
│       └── test.py             # LocMemCache, синхронный Celery (eager)
├── apps/
│   ├── abstracts/              # models.py, mixins.py, decorators.py, paginators.py, filters.py, localization.py, rate_limits.py
│   ├── users/                  # CustomUser, JWT login/register, caches.py, middlewares.py, permissions.py, tasks.py, management/commands/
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

## Доменная модель (14 сущностей)

| Приложение | Модели | Описание |
|---|---|---|
| `users` | `CustomUser` | Пользователи (вход по `email`, `preferred_language`, телефон, роли) |
| `categories` | `Category` | Категории авто с мультиязычными полями (`name_en/ru/kk`, `description_en/ru/kk`) |
| `cars` | `Brand`, `CarModel`, `City`, `Car`, `CarPhoto`, `AvailabilityBlock` | Справочники, объявления авто, фотогалерея и блокировки дат |
| `orders` | `RentalOrder` | Заказы на аренду: даты, `billable_days`, `price_per_day`, `total_amount`, статусы, `hold_expires_at` |
| `payments` | `Payment`, `Refund` | Оплата заказов и возвраты с `idempotency_key`, провайдером, статусами и `CheckConstraint` на суммы |
| `reviews` | `Review` | Отзыв `1..5` (1-к-1 к завершённому `RentalOrder`) с `original_language` и `comment_en/ru/kk` |
| `favourites` | `Favourite` | Избранные авто пользователя (`unique(user, car)`) |
| `matching` | `MatchingPreference` | Сохранённые фильтры поиска (`unique(user, name)`) |

---

## Основные API-эндпоинты

Защищённые запросы передают токен в заголовке `Authorization: JWT <access_token>` (и при необходимости `Accept-Language: ru|kk|en` для неавторизованных запросов).

| Группа | Префикс | Основные эндпоинты и пагинация |
|---|---|---|
| **JWT Auth** | `/api/token/` | `POST /api/token/`, `POST /api/token/refresh/`, `POST /api/token/verify/` |
| **Users** | `/api/users/v1/` | `POST /users/register`, `POST /users/login` (`@throttle("5/m")`), `GET/PATCH /users/me`, CRUD `/users/{id}` (`PageNumber`) |
| **Catalog** | `/api/cars/v1/`, `/api/categories/v1/` | Каталог авто и категорий с фильтрацией, кэшированием и `PageNumber` |
| **Orders** | `/api/orders/v1/` | Создание брони (`RentalOrder`), просмотр своих заказов (`PageNumber`), смена статусов |
| **Payments** | `/api/payments/v1/` | `GET/POST /payments` (`Cursor`), `GET /payments/{id}`, `POST /payments/{id}/pay` (атомарно обновляет платёж и заказ) |
| **Refunds** | `/api/payments/v1/` | `GET/POST /refunds` (`Cursor`), `GET /refunds/{id}` (валидация суммы возвратов ≤ суммы платежа) |
| **Reviews** | `/api/reviews/v1/` | `GET /reviews` (публично, `Cursor`, фильтры `?car=`, `?order=`, `?rating=`), `POST/PATCH/DELETE` (только арендатор завершённого заказа) |
| **Favourites & Matching** | `/api/favourites/v1/`, `/api/matching/v1/` | Избранное и сохранённые фильтры подбора |

---

## Быстрый старт

### 1. Виртуальное окружение и зависимости

```bash
git clone <url-репозитория>
cd CarRent
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Переменные окружения (`.env`)

Создайте файл `.env` в корне проекта (не коммитится в Git):

```env
CRM_SECRET_KEY=replace-with-a-long-random-secret-key
CRM_ENV_ID=local
CRM_ADMIN_URL=custom_admin/

# Redis & Celery
CRM_REDIS_HOST=127.0.0.1
CRM_REDIS_PORT=6379
CRM_REDIS_DB=1
REDIS_URL=redis://127.0.0.1:6379/1
CRM_REDIS_CACHE_URL=redis://127.0.0.1:6379/1
CRM_CELERY_BROKER_URL=redis://127.0.0.1:6379/0

# Опционально: Google Translate API для перевода отзывов
CRM_TRANSLATION_API_KEY=

# Почта (локально — вывод в консоль)
CRM_EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
CRM_FROM_EMAIL=CarRent <noreply@carrent.local>
```

### 3. Запуск Redis (Docker)

```bash
docker compose up -d
# Проверка:
docker compose exec redis redis-cli ping   # PONG
```

### 4. Миграции, переводы и суперпользователь

```bash
python manage.py migrate
python manage.py compilemessages --ignore=.venv
python manage.py createsuperuser
```

### 5. Запуск сервисов (3 терминала)

```bash
# Терминал 1 — Django
python manage.py runserver

# Терминал 2 — Celery worker (Windows: добавить --pool=threads --concurrency=4 или --pool=solo)
celery -A CarRent worker --loglevel=info --concurrency=4

# Терминал 3 — Celery Beat (запускать строго в одном экземпляре!)
celery -A CarRent beat --loglevel=info
```

Админ-панель с выбором языка в URL:
- `http://127.0.0.1:8000/en/custom_admin/`
- `http://127.0.0.1:8000/ru/custom_admin/`
- `http://127.0.0.1:8000/kk/custom_admin/`

---

## Тестирование и локализация

```bash
# Запуск всех тестов (LocMemCache, синхронный Celery)
python manage.py test --settings=CarRent.env.test

# Тесты конкретных приложений
python manage.py test apps.payments apps.reviews --settings=CarRent.env.test

# Обновление и компиляция переводов (требуется GNU gettext)
python manage.py makemessages -l ru -l kk --ignore=.venv
python manage.py compilemessages --ignore=.venv
```

---

## Периодические задачи Celery Beat

Настроены в `CarRent/base.py` / `CarRent/celery.py`:
- `orders.expire_holds` — отмена истёкших броней (каждую минуту)
- `payments.process_pending_refunds` — обработка ожидающих возвратов (каждые 5 минут)
- `apps.favourites.tasks.refresh_favourite_availability` — обновление доступности избранного (каждые 5 минут)
- `apps.cars.tasks.refresh_car_summaries` — обновление сводок по авто (каждые 10 минут)
- `apps.categories.tasks.refresh_all_category_statistics` — статистика категорий (каждые 10 минут)
- `apps.matching.tasks.refresh_saved_matches` — обновление подборок (каждые 10 минут)
- `apps.reviews.tasks.translate_pending_reviews` — перевод отзывов на `en`/`ru`/`kk` (раз в час)
- `apps.users.tasks.clear_expired_sessions` — очистка устаревших сессий (раз в сутки)
