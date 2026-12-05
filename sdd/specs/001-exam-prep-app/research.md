# Phase 0 Research: Приложение для подготовки к экзамену

Все NEEDS CLARIFICATION из Technical Context разрешены. Технический стек задан пользователем и конституцией; ниже зафиксированы решения по неоднозначным местам.

## 1. Кэш: Valkey через штатный RedisCache Django

- **Decision**: `CACHES["default"] = {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": env("CACHE_URL", "redis://valkey:6379/0"), "KEY_PREFIX": "exam_prep"}`. Python-зависимость `redis` обязательна: штатный RedisCache работает поверх клиента `redis`.
- **Rationale**: Valkey 8 протокольно совместим с Redis; это встроенный backend Django 5.2, без сторонних пакетов (принцип I). Конфигурация подтверждена документацией Django через context7 (`docs/topics/cache.txt`).
- **Alternatives considered**: `django-redis` (лишняя зависимость, не нужна); файловый/LocMem-кэш в проде (не выполняется требование Valkey).

## 2. Ключи кэша и инвалидация сигналами

- **Decision**: Кэшируются:
  - `topics:list` — список тем (с числом вопросов);
  - `leaderboard:{topic_id}` — таблица лидеров темы (лучший результат каждого пользователя);
  - `best_results:{topic_id}` — лучшие результаты по теме, используемые для карточек тем/лидеров;
  - `user_best:{user_id}` — лучшие результаты пользователя по темам.
  Инвалидация через `post_save`/`post_delete` сигналы:
  - `Topic`, `Question`, `AnswerOption` → `cache.delete("topics:list")` и все ключи лидерборда затронутой темы;
  - `Attempt` (создание/завершение/удаление) → `leaderboard:{topic_id}`, `best_results:{topic_id}`, `user_best:{user_id}`.
  Для «всех ключей темы» ключи удаляются точечно (`id` темы известен), без шаблонного удаления.
- **Rationale**: Штатный RedisCache не предоставляет `delete_pattern`; точечные `delete` надёжны и совместимы с любым backend (включая LocMemCache в тестах). Принцип VI требует инвалидации при каждом изменении.
- **Alternatives considered**: версионирование ключей через `cache.incr` (сложнее, лишнее состояние); `delete_pattern` (только в django-redis); TTL-only (нарушает принцип VI: устаревшие данные после изменения).

## 3. Состояние попытки в БД

- **Decision**: `Attempt.status` c `TextChoices`: `IN_PROGRESS = "in_progress"`, `COMPLETED = "completed"`. Старт теста создаёт попытку `in_progress` и снимки вопросов в одной транзакции. Завершение переводит в `completed`, проставляет `completed_at`, `score`, `total`. Брошенные попытки остаются `in_progress` и не попадают в историю/лидерборд.
- **Rationale**: Состояние в БД, а не в сессии, переживает перезапуск и поддерживает несколько вкладок; прямое требование ввода пользователя.
- **Alternatives needed**: хранить только в сессии (хрупко, теряется при перезапуске).

## 4. Неизменяемость ответа

- **Decision**: Ответ фиксируется условным UPDATE: `AttemptQuestion.objects.filter(pk=..., selected_index__isnull=True).update(selected_index=choice, answered_at=now())`. Если 0 строк обновлено — ответ уже был зафиксирован, повторный запрос игнорируется (пользователь видит сообщение и следующий вопрос). Выбор валидируется по снимку вариантов вопроса.
- **Rationale**: Атомарность на уровне БД исключает гонку «две вкладки/кнопка Назад» (FR-017), не полагаясь на UI.
- **Alternatives considered**: проверка в Python с последующим save (гонка); запрет только в шаблоне (небезопасно).

## 5. Снимки вопросов в попытке

- **Decision**: `AttemptQuestion` хранит `position`, `question_text`, `options` (JSON-список строк), `correct_index`, `selected_index` (nullable), `answered_at`. Название темы снимком хранится в `Attempt.topic_title`, FK на тему — `SET_NULL` для группировки, но отображение не зависит от неё.
- **Rationale**: FR-023/FR-024: удаление темы/изменение вопроса не искажает историю. Дублирование текста оправдано требованием.
- **Alternatives considered**: ссылки на живые Question/AnswerOption с историческим версионированием (сложно); JSON «моментальный снимок» всей попытки одним полем (труднее разбирать и запрашивать по вопросам).

## 6. Инварианты вопроса на уровне БД

- **Decision**:
  - `AnswerOption`: FK на вопрос, `order` (0..5), `text`, `is_correct`; `UniqueConstraint(question, order)`; частичный `UniqueConstraint(fields=["question"], condition=Q(is_correct=True), name="one_correct_option_per_question")`.
  - CHECK на `order BETWEEN 0 AND 5`.
  - Триггер PostgreSQL (в миграции): после INSERT/UPDATE/DELETE вариантов проверять, что у вопроса 2–6 вариантов и ровно один правильный; иначе `RAISE EXCEPTION` (откат транзакции).
  - На уровне приложения: `Question.full_clean()` + формы администратора с inline-вариантами и понятным сообщением.
- **Rationale**: FR-008/FR-009 и принцип IV: ограничения БД, а не только формы. Частичный уникальный индекс гарантирует «не более одного правильного», триггер — «не менее одного» и «2–6 вариантов» (CHECK по count между таблицами невозможен).
- **Alternatives considered**: только валидация формы (обход через ORM/shell нарушает FR-009); CHECK-ограничение на count (PostgreSQL не поддерживает агрегаты в CHECK).

## 7. Идемпотентные демо-данные при старте

- **Decision**: Management-команда `seed_demo` использует `get_or_create` по естественным ключам (`Topic.title`, `Question.text` в теме) и `update_or_create` для вариантов; 3 темы × 12 вопросов, по 4 варианта, ровно один правильный. Команда вызывается в entrypoint контейнера после `migrate` (и доступна как admin action). Повторный запуск не создаёт дубликатов и не меняет число тем/вопросов.
- **Rationale**: FR-011/FR-012, SC-005. Идемпотентность достигается естественными ключами, а не «если таблица пуста».
- **Alternatives considered**: фикстуры Django (`loaddata` перезаписывает по PK, может плодить дубликаты при изменении PK); загрузка «только если пусто» (не соответствует «идемпотентно при старте»).

## 8. Таблица лидеров и tie-break

- **Decision**: лучший результат пользователя по теме = завершённая попытка с максимальным `score`, при равенстве — с минимальным `completed_at` (и `id`). Запрос на PostgreSQL: `Attempt.objects.filter(topic=topic, status=COMPLETED).order_by("user_id", "-score", "completed_at", "id").distinct("user_id")`, затем сортировка в Python/queryset по `-score, completed_at`. Результат кэшируется.
- **Rationale**: FR-025/FR-026, SC-006. `DISTINCT ON` PostgreSQL выбирает ровно одну строку на пользователя; устойчивый tie-break предсказуем.
- **Alternatives considered**: агрегирование в Python всех попыток (дороже при 1000 попытках); `GROUP BY` с `MAX(score)` без выбора строки (не определить время достижения).

## 9. Аутентификация и роли

- **Decision**: встроенные `django.contrib.auth` (логин/пароль, хэширование PBKDF2), собственная `RegisterForm`/`RegisterView`; защита `LoginRequiredMixin`/`login_required`; администратор — `is_staff`/`is_superuser` (Django admin). Вход — по логину, без e-mail-подтверждения.
- **Rationale**: FR-001–FR-005; минимум кода (принцип I), безопасное хранение паролей «из коробки».
- **Alternatives considered**: кастомная модель пользователя (не нужна), allauth (лишняя зависимость).

## 10. Docker Compose, порт и healthchecks

- **Decision**: `docker-compose.yml` в `sdd/`:
  - `web`: build ., port `8001:8001`, gunicorn `exam.wsgi:application --bind 0.0.0.0:8001`, entrypoint `migrate && seed_demo && gunicorn`, `depends_on` db/valkey с `condition: service_healthy`;
  - `db`: `postgres:17`, healthcheck `pg_isready -U $POSTGRES_USER -d $POSTGRES_DB`;
  - `valkey`: `valkey/valkey:8`, healthcheck `valkey-cli ping`;
  - переменные из `.env` (`.env.example` в git).
- **Rationale**: Конституция V, требования ввода пользователя; порт 8001, т.к. 8000 занят vibe-версией.
- **Alternatives considered**: runserver в контейнере (не продакшен-сервер); отсутствие healthcheck (гонки старта).

## 11. Статика и UI

- **Decision**: шаблоны Django, Bootstrap 5 через CDN, `whitenoise` middleware для собственной статики (`static/css/app.css`), `STATIC_ROOT` для `collectstatic` в Dockerfile. Интерфейс на русском.
- **Rationale**: Требование пользователя; whitenoise избавляет от отдельного веб-сервера статики (принцип I).
- **Alternatives considered**: nginx-контейнер (избыточно), локальная сборка Bootstrap (лишние шаги).

## 12. Тестирование

- **Decision**: `manage.py test` (Django TestCase). В тестовых настройках `CACHES` переопределяется на `LocMemCache`, чтобы не зависеть от Valkey. Отдельный `test_cache.py` проверяет: попадание в кэш, сброс при `Topic`/`Question`/`Attempt` save/delete (через сигналы), отсутствие устаревших лидербордов. Остальные наборы: инварианты моделей, auth, сценарий теста и неизменяемость ответов, приватность (404), лидерборд, идемпотентность демо-данных.
- **Rationale**: Конституция II, требования пользователя «в тестах кэш LocMemCache; тесты на сброс кэша».
- **Alternatives considered**: pytest (не является стеком проекта); интеграционные тесты с реальным Valkey (медленно, хрупко).

## 13. Настройки окружения

- **Decision**: `exam/settings.py` читает `SECRET_KEY`, `DEBUG` (по умолчанию `False`), `ALLOWED_HOSTS`, `DATABASE_URL`-совместимые переменные (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`), `CACHE_URL`. Без сторонних env-парсеров — стандартный `os.environ`.
- **Rationale**: Принцип III; минимальные зависимости.
- **Alternatives considered**: `django-environ`/`python-decouple` (лишняя зависимость для лабораторной).
