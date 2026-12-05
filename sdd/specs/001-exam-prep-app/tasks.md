---

description: "Task list for exam prep app implementation"

---

# Tasks: Приложение для подготовки к экзамену

**Input**: Design documents from `/specs/001-exam-prep-app/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/http-routes.md, quickstart.md

**Tests**: Включены, потому что конституция проекта (принцип II, NON-NEGOTIABLE) требует автотестов для каждой пользовательской истории. Тестовые задачи не обязаны писаться по TDD: допустимо писать тесты вместе с реализацией истории, но история не считается завершённой, пока её набор тестов не проходит.

**Organization**: Задачи сгруппированы по пользовательским историям, чтобы каждую можно было реализовать и проверить независимо.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: можно выполнять параллельно (разные файлы, нет зависимостей от незавершённых задач)
- **[Story]**: принадлежность к истории (US1–US5)
- Пути к файлам указаны относительно корня `sdd/`

## Path Conventions

Одиночный Django-проект: `exam/` (настройки), `core/` (домен), `templates/`, `static/`, `core/tests/` — согласно plan.md.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Инициализация проекта и окружения

- [X] T001 Создать каркас Django-проекта в `manage.py`, `exam/__init__.py`, `exam/settings.py`, `exam/urls.py`, `exam/wsgi.py`, `exam/asgi.py`, `core/__init__.py`, `core/apps.py`, `core/migrations/__init__.py`, `core/tests/__init__.py`
- [X] T002 [P] Создать `requirements.txt` с зависимостями Django 5.2, psycopg[binary], redis, gunicorn, whitenoise
- [X] T003 Настроить `exam/settings.py`: env-driven `SECRET_KEY`, `DEBUG=False` по умолчанию, `ALLOWED_HOSTS`, PostgreSQL из `DB_*`, `CACHES` → `django.core.cache.backends.redis.RedisCache` с `CACHE_URL` и `KEY_PREFIX`, whitenoise, `TEMPLATES`/`STATIC`, `LANGUAGE_CODE=ru-ru`, `LOGIN_URL=/accounts/login/`, `LOGIN_REDIRECT_URL=/topics/`
- [X] T004 [P] Создать `Dockerfile` (gunicorn, `collectstatic`), `docker-compose.yml` (web на порту 8001, db postgres:17 с `pg_isready`, valkey valkey/valkey:8 с `valkey-cli ping`, entrypoint `gunicorn exam.wsgi`; миграции и `seed_demo` выполняются отдельными документированными командами из quickstart.md), `.env.example`, `.dockerignore`, `.gitignore`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Модели, миграции, кэш-инфраструктура и демо-данные, без которых не работает ни одна история

**⚠️ CRITICAL**: Работа над историями начинается только после этой фазы

- [X] T005 Создать модели `Topic` и `Question` в `core/models.py` с полями и ограничениями из `data-model.md`: `Topic.id`, `Topic.title`, `Topic.description`, `Topic.created_at`, `Question.id`, `Question.topic`, `Question.text`, `Question.created_at`
- [X] T006 Создать модель `AnswerOption` в `core/models.py` с полями `AnswerOption.id`, `AnswerOption.question`, `AnswerOption.order`, `AnswerOption.text`, `AnswerOption.is_correct` по `data-model.md`, включая `UNIQUE (question_id, order)`, частичный уникальный индекс «один правильный» и `CHECK (order BETWEEN 0 AND 5)`
- [X] T007 Создать модели `Attempt` и `AttemptQuestion` в `core/models.py` по `data-model.md`: `Attempt.id`, `Attempt.user`, `Attempt.topic`, `Attempt.topic_title`, `Attempt.status`, `Attempt.score`, `Attempt.total`, `Attempt.started_at`, `Attempt.completed_at`, `AttemptQuestion.id`, `AttemptQuestion.attempt`, `AttemptQuestion.position`, `AttemptQuestion.question_text`, `AttemptQuestion.options`, `AttemptQuestion.correct_index`, `AttemptQuestion.selected_index`, `AttemptQuestion.answered_at`, а также индексы `(user, -started_at)` и `(topic, status, score, completed_at)`, `UNIQUE (attempt_id, position)` и CHECK-ограничения
- [X] T008 Создать начальную миграцию и миграцию с отложенным constraint-триггером PostgreSQL `question_options_valid` (`DEFERRABLE INITIALLY DEFERRED`, проверка на COMMIT: 2–6 вариантов и ровно один правильный для `AnswerOption.order`/`AnswerOption.is_correct`) и триггером `attempt_snapshot_immutable` (BEFORE UPDATE на `core_attempt` и `core_attemptquestion`) в `core/migrations/`
- [X] T009 [P] Создать базовый шаблон и стили в `templates/base.html`, `static/css/app.css`
- [X] T010 [P] Связать корневую маршрутизацию в `exam/urls.py` и каркас `core/urls.py` (admin, accounts, core)
- [X] T011 [P] Реализовать ключи кэша и безопасный доступ с fallback на БД в `core/cache.py`
- [X] T012 Реализовать инвалидацию кэша сигналами для `Topic`, `Question`, `AnswerOption`, `Attempt` в `core/signals.py` и подключить их в `core/apps.py` (зависит от T011)
- [X] T013 Реализовать идемпотентную команду `seed_demo` (3 темы × 12 вопросов, `get_or_create` по естественным ключам) в `core/management/commands/seed_demo.py`

**Checkpoint**: Каркас готов — истории можно реализовывать параллельно

---

## Phase 3: User Story 1 - Прохождение теста по теме (Priority: P1) 🎯 MVP

**Goal**: Пользователь выбирает тему и проходит тест из случайных вопросов с фиксацией ответов и страницей результата

**Independent Test**: Зарегистрироваться, войти, загрузить демо-данные, выбрать тему, ответить на все вопросы и увидеть результат с разбором ошибок

### Tests for User Story 1

- [X] T014 [P] [US1] Написать тесты прохождения теста в `core/tests/test_quiz_flow.py`: 10 случайных вопросов, все вопросы при их числе < 10, сообщение при пустой теме, индикатор «Вопрос N из M», неизменяемость ответа при повторном POST, отклонение недопустимого индекса

### Implementation for User Story 1

- [X] T015 [US1] Реализовать `start_attempt`, `answer_question`, `finish_attempt` в `core/services.py`: снимки в одной транзакции, `min(10, N)`, условный UPDATE по `AttemptQuestion.selected_index IS NULL`, проверка индекса по `AttemptQuestion.options`, расчёт `Attempt.score`/`Attempt.total` и переход `Attempt.status` в `completed`
- [X] T016 [US1] Реализовать список тем и карточку темы в `core/views.py` и шаблон `templates/core/topics.html`
- [X] T017 [US1] Реализовать старт попытки, текущий вопрос, приём ответа и страницу результата в `core/views.py` (400 на недопустимый вариант, 302 вперёд на уже отвеченный вопрос)
- [X] T018 [US1] Создать шаблоны вопроса и результата в `templates/core/quiz.html`, `templates/core/result.html`
- [X] T019 [US1] Связать маршруты теста в `core/urls.py` согласно `contracts/http-routes.md`

**Checkpoint**: US1 полностью функциональна и проверяема независимо

---

## Phase 4: User Story 2 - Регистрация и вход (Priority: P1)

**Goal**: Посетитель регистрируется, входит, выходит; защищённые страницы недоступны анонимно

**Independent Test**: Зарегистрировать пользователя, войти, выйти и снова войти с теми же данными

### Tests for User Story 2

- [X] T020 [P] [US2] Написать тесты аутентификации в `core/tests/test_auth.py`: регистрация, вход, выход, редирект анонимного пользователя на login, ошибка при неверных данных

### Implementation for User Story 2

- [X] T021 [US2] Реализовать `RegisterForm` в `core/forms.py` с валидацией паролей для полей `User.username` и `User.password` (см. `data-model.md` → User)
- [X] T022 [US2] Реализовать view регистрации и подключить `login`/`logout` в `core/views.py`, `exam/urls.py`
- [X] T023 [US2] Создать шаблоны входа и регистрации в `templates/registration/login.html`, `templates/registration/register.html`
- [X] T024 [US2] Защитить все страницы приложения через `login_required` в `core/views.py` и проверить редиректы по `contracts/http-routes.md`

**Checkpoint**: US1 и US2 работают независимо

---

## Phase 5: User Story 3 - Мои результаты и приватность попыток (Priority: P2)

**Goal**: История своих попыток и 404 на чужую попытку по прямой ссылке

**Independent Test**: Пройти два теста под одним пользователем, увидеть обе попытки в «Мои результаты»; под другим пользователем открыть чужую попытку и получить 404

### Tests for User Story 3

- [X] T025 [P] [US3] Написать тесты приватности и истории в `core/tests/test_privacy.py`: своя попытка 200, чужая 404, анонимный редирект на login, сортировка `-started_at`, пустое состояние

### Implementation for User Story 3

- [X] T026 [US3] Реализовать проверку владельца попытки (404 для чужой) в `core/views.py`
- [X] T027 [US3] Реализовать страницу «Мои результаты» с историей завершённых попыток в `core/views.py`
- [X] T028 [US3] Создать шаблон истории в `templates/core/my_results.html`
- [X] T029 [US3] Связать маршруты `/my-results/` и `/attempts/<id>/` в `core/urls.py`

**Checkpoint**: US3 работает независимо от US4

---

## Phase 6: User Story 4 - Таблица лидеров по теме (Priority: P2)

**Goal**: Лучший результат каждого пользователя по теме с корректной сортировкой и кэшированием

**Independent Test**: Пройти тесты несколькими пользователями по одной теме и убедиться, что каждый пользователь один раз с лучшим результатом, сортировка по убыванию

### Tests for User Story 4

- [X] T030 [P] [US4] Написать тесты лидерборда в `core/tests/test_leaderboard.py`: лучший результат на пользователя, текущий пользователь присутствует в таблице, tie-break по раннему `completed_at`, пустое состояние, обновление после новой попытки

### Implementation for User Story 4

- [X] T031 [US4] Реализовать запрос лидерборда (`DISTINCT ON (user_id)` + сортировка по `-score, completed_at, id` для `Attempt.status`, `Attempt.score`, `Attempt.completed_at`) и кэширование в `core/services.py`, `core/cache.py`
- [X] T032 [US4] Реализовать view и шаблон таблицы лидеров в `core/views.py`, `templates/core/leaderboard.html`
- [X] T033 [US4] Связать маршрут лидерборда и ссылку с карточки темы в `core/urls.py`, `templates/core/topics.html`

**Checkpoint**: US3 и US4 работают независимо

---

## Phase 7: User Story 5 - Администрирование и сохранность истории (Priority: P3)

**Goal**: Управление контентом через admin, загрузка демо-данных и неизменяемые снимки пройденных тестов

**Independent Test**: Пройти тест, изменить вопрос и удалить тему в admin; страница результата и «Мои результаты» показывают прежние данные

### Tests for User Story 5

- [X] T034 [P] [US5] Написать тесты инвариантов, снимков и отложенного триггера в `core/tests/test_models.py`; тесты триггера БД выполнять только на `TransactionTestCase` (обычный `TestCase` не делает COMMIT); тесты `attempt_snapshot_immutable`: UPDATE score/снимка после `completed` и повторная запись `selected_index` отклоняются БД
- [X] T035 [P] [US5] Написать тесты идемпотентности демо-данных в `core/tests/test_demo_data.py`: 3 темы × 12 вопросов, повторный запуск не создаёт дубликатов

### Implementation for User Story 5

- [X] T036 [US5] Настроить Django admin для `Topic` и `Question` с inline-формой вариантов и понятной валидацией 2–6 вариантов/ровно один правильный (`AnswerOption.text`, `AnswerOption.is_correct`, `Question.topic`) в `core/admin.py`, `core/forms.py`; доступ только для `User.is_staff`/`User.is_superuser` (см. `data-model.md` → User)
- [X] T037 [US5] Добавить admin action «Загрузить демо-данные», вызывающий `seed_demo`, в `core/admin.py`
- [X] T038 [US5] Обеспечить неизменяемость завершённой попытки и чтение истории только из снимков `AttemptQuestion`/`Attempt` в `core/models.py`, `core/services.py`, `core/views.py`

**Checkpoint**: Все истории US1–US5 функциональны независимо

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Сквозные проверки, кэш-тесты и финальная валидация

- [ ] T039 [P] Написать тесты кэша в `core/tests/test_cache.py`: попадание, инвалидация сигналами, fallback на БД при недоступном Valkey (backend бросает ошибку соединения)
- [ ] T040 Настроить `LocMemCache` для запуска тестов в `exam/settings.py`
- [ ] T041 Добавить логирование ошибок кэша в `exam/settings.py`, `core/cache.py`
- [ ] T042 Прогнать полный набор тестов и сценарии `specs/001-exam-prep-app/quickstart.md` (docker compose, `seed_demo`, сценарии 1–6, проверка ключей Valkey)
- [ ] T043 Сверить покрытие FR-001–FR-027 по `specs/001-exam-prep-app/spec.md` и удалить мёртвый код в `core/`

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: без зависимостей
- **Foundational (Phase 2)**: зависит от Setup и блокирует все истории
- **User Stories (Phase 3–7)**: зависят от Foundational
  - US1 и US2 (P1) можно вести параллельно; для ручной проверки US1 нужен вход из US2
  - US3 и US4 (P2) используют завершённые попытки US1
  - US5 (P3) независима, но проверяет снимки на попытках из US1
- **Polish (Phase 8)**: после всех нужных историй

### User Story Dependencies

- **US1 (P1)**: после Foundational; в тестах используется `force_login`, поэтому не блокируется US2
- **US2 (P1)**: после Foundational; независима
- **US3 (P2)**: после Foundational; для данных нужны завершённые попытки (US1)
- **US4 (P2)**: после Foundational; для данных нужны завершённые попытки (US1)
- **US5 (P3)**: после Foundational; снимки проверяются на попытках US1

### Within Each User Story

- Тесты и реализация в одном инкременте; история завершена только когда её тесты проходят
- Сервисы до view, view до шаблонов и маршрутов

### Parallel Opportunities

- Setup: T002 и T004 параллельно
- Foundational: T009, T010, T011 параллельно
- Тестовые задачи каждой истории (T014, T020, T025, T030, T034+T035) можно вести параллельно с реализацией
- После Foundational истории US1–US5 можно распределить между исполнителями

---

## Parallel Example: User Story 1

```bash
# Тесты и шаблоны US1 можно готовить параллельно с сервисным слоем:
Task: "Написать тесты прохождения теста в core/tests/test_quiz_flow.py"
Task: "Реализовать start_attempt, answer_question, finish_attempt в core/services.py"
Task: "Создать шаблоны вопроса и результата в templates/core/quiz.html, templates/core/result.html"
```

---

## Implementation Strategy

### MVP First (User Stories 1 + 2)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational
3. Complete US2 (вход) и US1 (прохождение теста)
4. **STOP and VALIDATE**: пройти тест вручную по quickstart.md
5. Демонстрация MVP

### Incremental Delivery

1. Setup + Foundational → каркас готов
2. US1 + US2 → MVP
3. US3 → история и приватность
4. US4 → лидерборд и кэш
5. US5 → администрирование и снимки
6. Polish → кэш-тесты и финальная валидация

### Parallel Team Strategy

После Foundational: один исполнитель берёт US1, второй US2, затем US3/US4/US5 распределяются по готовности.

---

## Notes

- [P] = разные файлы и нет зависимостей от незавершённых задач
- Метка [Story] связывает задачу с историей для трассировки
- Каждая история независимо завершаема и тестируема
- Коммиты выполняются через skill `git-commit`, без `git push` без явной просьбы
