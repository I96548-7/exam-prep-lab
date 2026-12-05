# Implementation Plan: Приложение для подготовки к экзамену

**Branch**: `001-exam-prep-app` | **Date**: 2026-12-05 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-exam-prep-app/spec.md`

## Summary

Веб-приложение на Django для подготовки к экзамену: регистрация/вход, темы с вопросами и вариантами ответов, прохождение теста из 10 случайных вопросов с фиксацией ответов, страница результата, история «Мои результаты», таблица лидеров по теме и администрирование контента с «снимками» вопросов в попытках.

Технический подход: монолит Django 5.2 на Python 3.12, PostgreSQL 17 как хранилище, Valkey 8 как кэш (`django.core.cache.backends.redis.RedisCache`), gunicorn + whitenoise, Bootstrap 5 через CDN, всё в Docker Compose (web, db, valkey) на порту 8001. Попытка хранится в БД со статусом (`in_progress`/`completed`), ответы неизменяемы, состав вопросов фиксируется снимками при старте. Кэшируются список тем, таблицы лидеров и лучшие результаты; инвалидация — через сигналы Django. Valkey используется только как ускоритель: при его отказе приложение читает данные из PostgreSQL и отвечает 200, а не 500; ошибки кэша перехватываются и логируются. Демо-данные (3 темы × 12 вопросов) загружаются идемпотентной management-командой `seed_demo`; как и миграции, она запускается отдельной документированной командой (quickstart.md), а не из entrypoint. Тесты используют `LocMemCache` и проверяют инвалидацию кэша, деградацию без Valkey, а тесты отложенного триггера БД выполняются на `TransactionTestCase`.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: Django 5.2 LTS, psycopg (PostgreSQL driver), redis (клиент для `RedisCache`), gunicorn, whitenoise, Bootstrap 5 (CDN)

**Storage**: PostgreSQL 17 (основное хранилище), Valkey 8 (кэш через `django.core.cache.backends.redis.RedisCache`)

**Testing**: Django test runner (`python manage.py test`), в тестах кэш переопределяется на `LocMemCache`; отдельные тесты на сброс кэша сигналами; тест деградации при недоступном Valkey (backend бросает ошибку соединения, страницы читают данные из БД); тесты отложенного триггера БД — только на `TransactionTestCase` (обычный `TestCase` не делает COMMIT, поэтому отложенный триггер не сработает и тест пройдёт даже со сломанным триггером)

**Target Platform**: Linux-сервер, запуск через Docker Compose (сервисы web, db, valkey); сайт на порту 8001

**Project Type**: Web application (Django-монолит, server-rendered templates)

**Performance Goals**: страницы списка тем и таблицы лидеров < 1 с при 1000 попыток и 100 пользователях (SC-007); корректная таблица лидеров при 100 пользователях и 1000 попытках (SC-006)

**Constraints**: только PostgreSQL и Valkey как внешние сервисы (конституция I); Valkey не влияет на доступность сайта — при его отказе данные берутся из БД; порт 8001 (8000 занят vibe-версией); `DEBUG=False` по умолчанию; секреты только в `.env`; интерфейс на русском языке

**Scale/Scope**: учебная лабораторная: ~100 пользователей, ~1000 попыток, 3 демо-темы по 12 вопросов, 10 вопросов на тест

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Принцип | Проверка плана | Статус |
|---------|----------------|--------|
| I. Простота | Один Django-монолит, один app `core`, внешние сервисы только PostgreSQL и Valkey | PASS |
| II. Тесты обязательны | Каждая user story (US1–US5) покрывается автотестами; тесты на инварианты, приватность, снимки, кэш, деградацию без Valkey; тесты отложенного триггера БД — на `TransactionTestCase` | PASS |
| III. Безопасность по умолчанию | `.env` + `.env.example`, `DEBUG=False` по умолчанию, `.dockerignore`, доступ к попыткам только владельцу (404 остальным) | PASS |
| IV. Целостность данных на уровне БД | NOT NULL/UNIQUE/FK/CHECK в моделях, частичный уникальный индекс «один правильный вариант», отложенный constraint-триггер БД (проверка на COMMIT) на «2–6 вариантов и ровно один правильный», триггер неизменяемости завершённой попытки | PASS |
| V. Воспроизводимый запуск | `docker compose up` поднимает web/db/valkey; gunicorn в проде, whitenoise для статики; healthchecks у db и valkey | PASS |
| VI. Производительность через кэширование | Кэш тем, таблиц лидеров, лучших результатов в Valkey; инвалидация сигналами при каждом изменении; кэш — только ускоритель: при отказе Valkey данные берутся из БД (без 500); тесты инвалидации и деградации | PASS |
| VII. Язык проекта | UI и документация на русском, код/имена/комментарии на английском | PASS |

Нарушений нет — раздел Complexity Tracking не заполняется.

Повторная проверка после Phase 1 (сверка с `data-model.md`): все принципы в статусе PASS; отложенный триггер целостности вопроса проверяется на COMMIT, поэтому его тесты выполняются на `TransactionTestCase`.

## Project Structure

### Documentation (this feature)

```text
specs/001-exam-prep-app/
├── plan.md              # This file (/speckit.plan command output)
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/
│   └── http-routes.md   # Phase 1 output (HTTP/UI contracts)
├── checklists/
│   └── requirements.md  # /speckit.checklist output
├── spec.md
└── tasks.md             # Phase 2 output (/speckit.tasks command - NOT created here)
```

### Source Code (repository root)

Код SDD-версии располагается в каталоге `sdd/` (рядом с `.specify/` и `specs/`).

```text
sdd/
├── manage.py
├── exam/                            # Django project package
│   ├── __init__.py
│   ├── settings.py                  # env-driven settings, CACHES → Valkey, whitenoise
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
├── core/                            # single Django app (domain)
│   ├── models.py                    # Topic, Question, AnswerOption, Attempt, AttemptQuestion
│   ├── forms.py                     # RegisterForm, question/option admin forms
│   ├── views.py                     # topics, quiz flow, results, leaderboard
│   ├── urls.py
│   ├── admin.py                     # content admin + «Загрузить демо-данные» action
│   ├── apps.py                      # ready() → signals import
│   ├── signals.py                   # cache invalidation on Topic/Question/Attempt changes
│   ├── services.py                  # start_attempt, answer_question, finish_attempt, leaderboard
│   ├── cache.py                     # cache keys, safe access with DB fallback, invalidation helpers
│   ├── management/
│   │   └── commands/
│   │       └── seed_demo.py         # idempotent demo data loader
│   ├── migrations/                  # schema + DB trigger migration
│   └── tests/
│       ├── __init__.py
│       ├── test_models.py           # invariants, constraints, snapshots, deferred trigger (TransactionTestCase)
│       ├── test_auth.py             # registration/login/logout, redirects
│       ├── test_quiz_flow.py        # 10 random questions, progress, answer immutability
│       ├── test_privacy.py          # own attempt 200, foreign attempt 404
│       ├── test_leaderboard.py     # best per user, ordering, tie-break
│       ├── test_cache.py           # cache hits, invalidation via signals, fallback when Valkey is down
│       └── test_demo_data.py       # 3×12, idempotent reload
├── templates/
│   ├── base.html
│   ├── registration/login.html
│   └── core/
│       ├── topics.html
│       ├── quiz.html
│       ├── result.html
│       ├── my_results.html
│       └── leaderboard.html
├── static/
│   └── css/app.css
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── .dockerignore
└── .gitignore
```

**Structure Decision**: Single-project Django web application (вариант «Web application» сведён к одному backend-монолиту). Отдельный frontend не нужен: шаблоны Django + Bootstrap 5 через CDN. Один app `core` покрывает домен; разделение на `accounts`/`quiz`/`leaderboard` отклонено как избыточное для масштаба лабораторной (принцип I).

## Complexity Tracking

> Нарушений конституции нет; таблица пуста.
