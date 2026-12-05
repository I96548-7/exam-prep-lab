# Data Model: Приложение для подготовки к экзамену

Схема БД: PostgreSQL 17. Все ограничения дублируются на уровне моделей Django и миграций (конституция IV).

## User (django.contrib.auth.models.User)

Встроенная модель, отдельной таблицы домена не требует.

| Поле | Тип | Ограничения |
|------|-----|-------------|
| username | CharField(150) | UNIQUE, NOT NULL |
| password | CharField(128) | NOT NULL, хранится только хэш |
| is_staff / is_superuser | Boolean | роль администратора |

**Правила**: регистрация по логину и паролю; e-mail не требуется. Администратор = `is_staff=True` (доступ в Django admin). Пароль никогда не отображается (FR-004).

## Topic

| Поле | Тип | Ограничения |
|------|-----|-------------|
| id | BigAutoField | PK |
| title | CharField(200) | UNIQUE, NOT NULL |
| description | TextField | blank=True |
| created_at | DateTimeField | auto_now_add |

**Связи**: 1:N с Question, 1:N с Attempt.
**Правила**: удаление темы не удаляет завершённые попытки (Attempt.topic = SET_NULL + снимок названия).

## Question

| Поле | Тип | Ограничения |
|------|-----|-------------|
| id | BigAutoField | PK |
| topic | FK(Topic) | on_delete=CASCADE, related_name="questions" |
| text | TextField | NOT NULL |
| created_at | DateTimeField | auto_now_add |

**Связи**: 1:N с AnswerOption.
**Правила (FR-007–FR-009)**:
- у вопроса от 2 до 6 вариантов;
- ровно один правильный вариант;
- инвариант проверяется формой/admin-интерфейсом и на уровне БД (см. AnswerOption).

## AnswerOption

| Поле | Тип | Ограничения |
|------|-----|-------------|
| id | BigAutoField | PK |
| question | FK(Question) | on_delete=CASCADE, related_name="options" |
| order | PositiveSmallIntegerField | CHECK `0 <= order <= 5` |
| text | CharField(500) | NOT NULL |
| is_correct | Boolean | NOT NULL, default=False |

**Ограничения БД**:
- `UNIQUE (question_id, order)` — `uniq_option_order_per_question`;
- `UNIQUE (question_id) WHERE is_correct` — `one_correct_option_per_question` (не более одного правильного);
- `CHECK (order BETWEEN 0 AND 5)`;
- триггер `question_options_valid` (PostgreSQL, в миграции): `CONSTRAINT TRIGGER ... DEFERRABLE INITIALLY DEFERRED` — на INSERT/UPDATE/DELETE вариантов проверяет по вопросу `2 <= count(*) <= 6` и `count(*) FILTER (WHERE is_correct) = 1` **при COMMIT** транзакции, иначе `RAISE EXCEPTION` (откат транзакции). Отложенность нужна, чтобы admin мог сохранить варианты по одному в одной транзакции без ложных срабатываний на промежуточном состоянии.

**Тесты триггера**: только `TransactionTestCase`. Обычный `TestCase` оборачивает тест в транзакцию и никогда не делает COMMIT, поэтому отложенный триггер не сработает и тест пройдёт даже со сломанным триггером.

**Правила**: для вопроса нельзя сохранить менее 2 или более 6 вариантов, ноль или два+ правильных (FR-008, FR-009, SC-008).

## Attempt

| Поле | Тип | Ограничения |
|------|-----|-------------|
| id | BigAutoField | PK |
| user | FK(User) | on_delete=CASCADE, related_name="attempts" |
| topic | FK(Topic) | on_delete=SET_NULL, null=True, blank=True |
| topic_title | CharField(200) | NOT NULL — снимок названия темы |
| status | CharField(20) | choices: `in_progress`, `completed`; CHECK по значениям; default `in_progress` |
| score | PositiveSmallIntegerField | default 0 |
| total | PositiveSmallIntegerField | default 0 |
| started_at | DateTimeField | auto_now_add |
| completed_at | DateTimeField | null=True, blank=True |

**Индексы**: `(user, -started_at)` для «Мои результаты»; `(topic, status, score, completed_at)` для лидерборда.

**Связи**: 1:N с AttemptQuestion.

**Правила**:
- завершённая попытка неизменяема (FR-022) — запрет изменения снимков, score, total и completed_at после `completed` на уровне сервиса и на уровне БД (триггер `attempt_snapshot_immutable`: UPDATE `Attempt` после `completed` не может менять status/score/total/completed_at/topic_title; UPDATE `AttemptQuestion` не может менять уже записанный `selected_index` или снимки завершённой попытки);
- попытка принадлежит только прошедшему её пользователю; доступ к чужой → 404 (FR-021);
- в историю и лидерборд попадают только `completed` (FR-020, FR-025);
- `status` — источник истины о состоянии попытки (а не сессия): `in_progress` не попадает в историю и лидерборд.

**State transitions**:

```text
[нет] --start_attempt--> in_progress --answer all questions--> completed
                              |
                              └── брошена: остаётся in_progress, в историю не входит
```

- `start_attempt`: создаёт Attempt(status=in_progress) + N AttemptQuestion в одной транзакции; N = min(10, число доступных вопросов темы); при N=0 попытка не создаётся.
- `answer_question`: фиксирует `selected_index` только если он NULL (условный UPDATE). После ответа на последний вопрос попытка переводится в `completed`, считается score.
- `completed` → изменений нет.

## AttemptQuestion

| Поле | Тип | Ограничения |
|------|-----|-------------|
| id | BigAutoField | PK |
| attempt | FK(Attempt) | on_delete=CASCADE, related_name="attempt_questions" |
| position | PositiveSmallIntegerField | NOT NULL |
| question_text | TextField | NOT NULL — снимок |
| options | JSONField (list[str]) | NOT NULL — снимок списка вариантов |
| correct_index | PositiveSmallIntegerField | NOT NULL — снимок правильного ответа |
| selected_index | PositiveSmallIntegerField | null=True, blank=True |
| answered_at | DateTimeField | null=True, blank=True |

**Ограничения**: `UNIQUE (attempt_id, position)`; `CHECK (correct_index >= 0)`; `CHECK (selected_index IS NULL OR selected_index >= 0)`.

**Правила**:
- снимок заполняется при старте теста из текущих Question/AnswerOption (FR-019, FR-023);
- `selected_index` записывается один раз, повторно не меняется (FR-017);
- `selected_index` валидируется как индекс из снимка `options`; ответ вне списка отклоняется (edge case);
- изменение/удаление Question, AnswerOption или Topic после старта не влияет на снимок (FR-024);
- страница результата и «Мои результаты» читают только снимки `AttemptQuestion` (и поля `Attempt`), не обращаясь к живым Question/AnswerOption/Topic, поэтому правки администратора не меняют историю.

## Производные представления

- **Таблица лидеров темы**: по завершённым Attempt темы — лучшая попытка каждого пользователя (max score; при равенстве — более ранний `completed_at`), сортировка по `-score, completed_at, id`. Кэшируется (`leaderboard:{topic_id}`).
- **Лучшие результаты**: те же данные в разрезе пользователя по темам (`best_results:{topic_id}`, `user_best:{user_id}`).
- **Кэш (Valkey)**: только ускорение. При недоступности Valkey производные представления вычисляются из БД, ошибка кэша перехватывается и логируется; страница отвечает 200, а не 500.

## Проверки целостности (сводка)

| Инвариант | Уровень приложения | Уровень БД |
|-----------|--------------------|------------|
| 2–6 вариантов у вопроса | form/admin + `full_clean` | отложенный триггер (проверка на COMMIT) |
| ровно один правильный вариант | form/admin + `full_clean` | частичный UNIQUE + отложенный триггер |
| уникальность темы по названию | admin | UNIQUE |
| ответ фиксируется один раз | сервис (условный UPDATE) | CHECK + UPDATE ... WHERE selected_index IS NULL |
| снимки попытки неизменяемы | сервис/запрет правок | триггер `attempt_snapshot_immutable` (BEFORE UPDATE) |

**Проверка отложенных ограничений**: тесты на триггер выполняются на `TransactionTestCase` (реальный COMMIT). В обычном `TestCase` транзакция откатывается и не коммитится, поэтому отложенный триггер не срабатывает и тест может пройти при сломанной проверке.
