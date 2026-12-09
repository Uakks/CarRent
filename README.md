# CarRent

Backend-сервис платформы аренды автомобилей на **Django** и **Django REST Framework**, спроектированный по архитектурным стандартам эталонного проекта `crm-django` (JWT-аутентификация, пагинация, версионирование API `v1/`, кэширование и локализация `en`/`ru`/`kk`, `django-debug-toolbar`) и расширенный доменной моделью CarRent (14 моделей, Redis, Celery и rate limiting).

---

## Стек технологий

- **Python 3.12+**
- **Django** & **Django REST Framework**
- **JWT-аутентификация:** `djangorestframework-simplejwt` (заголовок `Authorization: JWT <access_token>`)
- **Redis** (`django-redis` / `redis`) — кэширование предпочитаемого языка пользователя, rate limiting, брокер Celery
- **Celery + Celery Beat** — фоновые и периодические задачи
- **Django Debug Toolbar** — профилирование SQL-запросов в локальной разработке
- **python-decouple** — управление конфигурацией через `.env`
- **SQLite** (локальная разработка) / **PostgreSQL** (production)
- **i18n** — локализация интерфейса, админки (`i18n_patterns`), сообщений об ошибках и контента на `en`, `ru`, `kk`

---

## Архитектурные стандарты (на базе `crm-django`)

1. **Конфигурация окружений:**
   - `CarRent/conf.py` — загрузка `.env`, настройки `REST_FRAMEWORK` и `SIMPLE_JWT`.
   - `CarRent/base.py` — разделение на `DJANGO_AND_THIRD_PARTY_APPS` и `PROJECT_APPS`, Redis, Celery, i18n.
   - `CarRent/env/{local,prod,test}.py` — настройки для разных сред.
2. **Общие абстракции (`apps/abstracts/`):**
   - `models.py` — `TimestampedModel` / `UUIDModel` (`created_at`, `updated_at`, `deleted_at`, soft delete через `delete()`).
   - `mixins.py` — `DRFResponseMixin` (`get_drf_response`) для единого формата ответов и пагинации.
   - `decorators.py` — `@validate_serializer_data` и `@find_queryset_object_by_query_pk`.
   - `paginators.py` — `CustomPageNumberPagination` (`count`, `pages`, `page`, `next`, `previous`, `results`), `CustomLimitOffsetPagination`, `CustomCursorPagination`.
   - `api.py`, `localization.py`, `rate_limits.py` — базовый `ActiveModelViewSet`, определение языка и ограничение частоты запросов.
3. **Модели и БД:**
   - Константы длин/ограничений на уровне класса модели, `on_delete=PROTECT` для защиты от каскадного удаления, явные `UniqueConstraint` и `CheckConstraint` в `Meta.constraints`.
4. **Сериализаторы:**
   - Разделение по назначению: `BaseSerializer` → `ListSerializer`, `DetailSerializer`, `CreateSerializer`, `UpdateSerializer`.
5. **Права доступа (`permissions.py`):**
   - Объектные пермишены по принципу владельца или администратора (`IsUserOwner`, `IsUserOwnerOrAdmin`, `PaymentPermission`, `RefundPermission`, `ReviewPermission`).
6. **Локализация и кэш:**
   - Кэширование `preferred_language` в Redis с инвалидацией при обновлении профиля + middleware активации языка для каждого запроса.
7. **Админ-панель:**
   - Регистрация через `@register(...)`, настроенные `list_display`, `list_filter`, `search_fields`, `readonly_fields`, `fieldsets`, HTML-индикаторы (`format_html`) и защищённые `@action(..., permissions=("change",))`.

---

## Структура проекта

```text
CarRent/
├── CarRent/
│   ├── base.py                 # Базовые настройки Django, Redis, Celery, i18n, Debug Toolbar
│   ├── conf.py                 # Переменные окружения, REST_FRAMEWORK, SIMPLE_JWT
│   ├── celery.py               # Конфигурация Celery
│   ├── urls.py                 # API-роуты, JWT-эндпоинты, i18n_patterns для admin, debug_toolbar
│   └── env/
│       ├── local.py            # Локальная среда (DEBUG=True, INTERNAL_IPS)
│       ├── prod.py             # Production-среда
│       └── test.py             # Тестовая среда (LocMemCache, eager Celery)
├── apps/
│   ├── abstracts/              # Базовые модели, миксины, декораторы, пагинаторы, rate_limits, localization
│   ├── users/                  # CustomUser, регистрация/логин (JWT), кэш языка, permissions, tasks
│   ├── categories/             # Категории автомобилей (en/ru/kk)
│   ├── cars/                   # Brand, CarModel, City, Car, CarPhoto, AvailabilityBlock
│   ├── orders/                 # Заказы на аренду (RentalOrder)
│   ├── payments/               # Платежи и возвраты (Payment, Refund), permissions, serializers, views, tasks
│   ├── reviews/                # Отзывы и рейтинги (Review), автоперевод комментариев, permissions, tasks
│   ├── favourites/             # Избранные автомобили (Favourite)
│   └── matching/               # Сохранённые фильтры подбора (MatchingPreference)
├── locale/                     # Файлы переводов (ru, kk)
├── compose.yaml                # Docker Compose (Redis)
├── manage.py
└── requirements.txt
```

---

## Доменная модель (14 сущностей)

| Приложение | Модели | Описание |
|---|---|---|
| `users` | `CustomUser` | Пользователи (логин по `email`, `preferred_language`, телефон, роли) |
| `categories` | `Category` | Категории авто с мультиязычными полями (`name_en/ru/kk`, `description_en/ru/kk`) |
| `cars` | `Brand`, `CarModel`, `City`, `Car`, `CarPhoto`, `AvailabilityBlock` | Справочники, объявления авто, фотогалерея и блокировки доступности |
| `orders` | `RentalOrder` | Заказы на аренду: даты, `billable_days`, `price_per_day`, `total_amount`, статусы, `hold_expires_at` |
| `payments` | `Payment`, `Refund` | Оплата заказов и возвраты с `idempotency_key`, провайдером и статусами |
| `reviews` | `Review` | Отзыв `1..5` (1-к-1 к завершённому `RentalOrder`) с комментариями `comment_en/ru/kk` |
| `favourites` | `Favourite` | Избранные авто пользователя (`unique(user, car)`) |
| `matching` | `MatchingPreference` | Сохранённые фильтры поиска (`unique(user, name)`) |

---

## Основные API-эндпоинты (финальная структура)

Все защищённые запросы передают JWT-токен в заголовке:
```http
Authorization: JWT <access_token>
```

| Группа | Префикс | Основные эндпоинты |
|---|---|---|
| **JWT Auth** | `/api/token/` | `POST /api/token/`, `POST /api/token/refresh/`, `POST /api/token/verify/` |
| **Users** | `/api/users/v1/` | `POST .../register`, `POST .../login`, `GET/PATCH .../me`, CRUD `/users/{id}` |
| **Catalog** | `/api/cars/v1/`, `/api/categories/v1/` | Список/детали авто и категорий (с пагинацией и фильтрацией), фото, блокировки дат |
| **Orders** | `/api/orders/v1/` | Создание брони (`RentalOrder`), просмотр своих заказов, смена статусов |
| **Payments** | `/api/payments/v1/` | `GET/POST /payments`, `GET /payments/{id}`, `POST /payments/{id}/pay` |
| **Refunds** | `/api/payments/v1/` | `GET/POST /refunds`, `GET /refunds/{id}` (с проверкой суммы возврата ≤ суммы платежа) |
| **Reviews** | `/api/reviews/v1/` | `GET /reviews` (публично, фильтры `?car=`, `?order=`, `?rating=`), `POST/PATCH/DELETE` (только арендатор завершённого заказа) |
| **Favourites & Matching** | `/api/favourites/v1/`, `/api/matching/v1/` | Управление избранным и сохранёнными фильтрами подбора |

### Пагинация
Поддерживаются три стратегии из `apps/abstracts/paginators.py`:
- **PageNumber:** `?page=1&page_size=10` (возвращает `count`, `pages`, `page`, `next`, `previous`, `results`)
- **LimitOffset:** `?limit=20&offset=40`
- **Cursor:** `?cursor=...&page_size=10`

---

## Быстрый старт

### 1. Клонирование и виртуальное окружение

```bash
git clone <url-репозитория>
cd CarRent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Переменные окружения (`.env`)

Создайте файл `.env` в корне проекта:

```env
CRM_SECRET_KEY=replace-with-a-secure-secret-key
CRM_ENV_ID=local
CRM_ADMIN_URL=admin/

# Redis & Celery
CRM_REDIS_HOST=127.0.0.1
CRM_REDIS_PORT=6379
CRM_REDIS_DB=1
REDIS_URL=redis://127.0.0.1:6379/1
CRM_REDIS_CACHE_URL=redis://127.0.0.1:6379/1
CRM_CELERY_BROKER_URL=redis://127.0.0.1:6379/0

# Опционально: Google Translate API для автоперевода отзывов
CRM_TRANSLATION_API_KEY=

# Почта (локально — вывод в консоль)
CRM_EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
CRM_FROM_EMAIL=CarRent <noreply@example.com>
```

> `CRM_ENV_ID` выбирает модуль настроек `CarRent.env.<CRM_ENV_ID>` (`local`, `prod` или `test`).

### 3. Запуск Redis (Docker)

```bash
docker compose up -d
```

### 4. Миграции и суперпользователь

```bash
python manage.py migrate
python manage.py createsuperuser
```

### 5. Запуск сервера разработки и Celery

```bash
# Django-сервер
python manage.py runserver

# В отдельных терминалах: Celery worker и Celery Beat
celery -A CarRent worker -l info
celery -A CarRent beat -l info
```

Админ-панель (с учётом `i18n_patterns`): `http://127.0.0.1:8000/en/admin/`, `/ru/admin/`, `/kk/admin/`.

---

## Тестирование

```bash
# Все тесты (LocMemCache, синхронный Celery, без внешнего Redis)
python manage.py test --settings=CarRent.env.test

# Тесты конкретных модулей
python manage.py test apps.payments apps.reviews --settings=CarRent.env.test
```

---

## Локализация (i18n)

Поддерживаемые языки: `en` (по умолчанию), `ru`, `kk`. Язык определяется по `preferred_language` пользователя (кэшируется в Redis) либо по заголовку `Accept-Language`.

```bash
python manage.py makemessages -l ru -l kk
python manage.py compilemessages
```

---

## Периодические задачи Celery Beat

Настроены в `CarRent/base.py`:
- `orders.expire_holds` — отмена истёкших броней (раз в минуту)
- `payments.process_pending_refunds` — обработка ожидающих возвратов (раз в 5 минут)
- `apps.favourites.tasks.refresh_favourite_availability` — обновление доступности избранного (раз в 5 минут)
- `apps.cars.tasks.refresh_car_summaries` — обновление сводок по авто (раз в 10 минут)
- `apps.categories.tasks.refresh_all_category_statistics` — статистика категорий (раз в 10 минут)
- `apps.matching.tasks.refresh_saved_matches` — обновление подборок (раз в 10 минут)
- `apps.reviews.tasks.translate_pending_reviews` — автоперевод отзывов на `en`/`ru`/`kk` (раз в час)
- `apps.users.tasks.clear_expired_sessions` — очистка устаревших сессий (раз в сутки)
