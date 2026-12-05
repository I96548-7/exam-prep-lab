# exam-prep-lab

Лабораторная работа: веб-приложение для подготовки к экзамену на Django. В репозитории две версии одного приложения:

- **`vibe/`** — вайб-версия: приложение, написанное AI-агентом по свободному описанию задачи (порт **8000**).
- **`sdd/`** — версия, разработанная по методологии Spec-Driven Development (Spec Kit), с кэшем Valkey (порт **8001**).

Приложение: регистрация и вход, темы с вопросами, тест из 10 случайных вопросов с фиксацией ответов, страница результата с разбором ошибок, история «Мои результаты», в SDD-версии дополнительно таблица лидеров и администрирование контента со «снимками» пройденных тестов.

## Стек

- Python 3.12, Django 5.2, PostgreSQL 17
- Valkey 8 (кэш в SDD-версии), gunicorn, whitenoise, Bootstrap 5 (CDN)
- Docker Compose

## Структура

```text
.
├── vibe/                 # вайб-версия (8000): Django + PostgreSQL
├── sdd/                  # SDD-версия (8001): Django + PostgreSQL + Valkey
│   ├── specs/001-exam-prep-app/   # spec.md, plan.md, data-model.md, tasks.md, analysis.md
│   └── .specify/                 # конституция проекта и шаблоны Spec Kit
├── docs/                 # отчёты (report-3/4/5.md, vibe-log.md) и скриншоты (docs/img/)
├── .opencode/skills/gitcommit/    # skill агента для оформления коммитов
├── AGENTS.md             # правила работы AI-агента в проекте
└── opencode.jsonc        # конфигурация opencode
```

## Запуск

Секреты в git не хранятся: в каждом каталоге скопируйте `.env.example` в `.env` и при необходимости отредактируйте.

### vibe (порт 8000)

```bash
cd vibe
cp .env.example .env
docker compose up --build -d
```

Миграции применяются автоматически при старте контейнера. Приложение: http://localhost:8000

### sdd (порт 8001)

```bash
cd sdd
cp .env.example .env
docker compose up --build -d
docker compose exec web python manage.py migrate
docker compose exec web python manage.py seed_demo   # 3 темы по 12 вопросов
```

Приложение: http://localhost:8001. Администратор создаётся командой `docker compose exec web python manage.py createsuperuser`.

## Тесты

```bash
cd vibe && docker compose exec web python manage.py test   # 17 тестов
cd sdd  && docker compose exec web python manage.py test   # 60 тестов
```

## Гайд: лабораторная с AI-агентом opencode (оценки 3, 4 и 5)

- **Оценка 3** — рабочий минимум: поднять `vibe/` и показать основной сценарий (регистрация, выбор темы, прохождение теста, результат). Отчёт: [docs/report-3.md](docs/report-3.md).
- **Оценка 4** — вайб-разработка: приложение собрано AI-агентом opencode по описанию (`AGENTS.md`, skill `git-commit`), результат проверен вручную и описан в журнале [docs/vibe-log.md](docs/vibe-log.md) и отчёте [docs/report-4.md](docs/report-4.md).
- **Оценка 5** — SDD: разработка по цепочке «конституция → спецификация → план → задачи → реализация → анализ», плюс кэш Valkey и сравнительный отчёт [docs/report-5.md](docs/report-5.md).

## Отчёты

- [docs/report-3.md](docs/report-3.md) — базовая версия приложения
- [docs/report-4.md](docs/report-4.md) — вайб-версия и работа с агентом
- [docs/report-5.md](docs/report-5.md) — SDD-версия и сравнение с vibe
- [docs/vibe-log.md](docs/vibe-log.md) — журнал проверки vibe-версии
- Скриншоты обеих версий: [docs/img/](docs/img/)
