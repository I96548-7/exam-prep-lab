import random

from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import Attempt, AttemptQuestion, Question

QUESTIONS_PER_ATTEMPT = 10


class EmptyTopicError(Exception):
    pass


class InvalidOptionError(Exception):
    pass


@transaction.atomic
def start_attempt(user, topic):
    question_ids = list(
        Question.objects.filter(topic=topic).values_list("id", flat=True)
    )
    if not question_ids:
        raise EmptyTopicError()
    chosen_ids = random.sample(
        question_ids, min(QUESTIONS_PER_ATTEMPT, len(question_ids))
    )
    questions = {
        question.id: question
        for question in Question.objects.filter(id__in=chosen_ids).prefetch_related(
            "options"
        )
    }
    attempt = Attempt.objects.create(
        user=user,
        topic=topic,
        topic_title=topic.title,
        total=len(chosen_ids),
    )
    snapshots = []
    for position, question_id in enumerate(chosen_ids):
        question = questions[question_id]
        options = list(question.options.all())
        snapshots.append(
            AttemptQuestion(
                attempt=attempt,
                position=position,
                question_text=question.text,
                options=[option.text for option in options],
                correct_index=next(
                    index for index, option in enumerate(options) if option.is_correct
                ),
            )
        )
    AttemptQuestion.objects.bulk_create(snapshots)
    return attempt


@transaction.atomic
def answer_question(attempt, position, option_index):
    attempt_question = attempt.attempt_questions.get(position=position)
    if (
        not isinstance(option_index, int)
        or isinstance(option_index, bool)
        or option_index < 0
        or option_index >= len(attempt_question.options)
    ):
        raise InvalidOptionError()
    if attempt.status != Attempt.Status.IN_PROGRESS:
        return False, True
    recorded = AttemptQuestion.objects.filter(
        pk=attempt_question.pk,
        selected_index__isnull=True,
    ).update(selected_index=option_index, answered_at=timezone.now())
    completed = False
    if not attempt.attempt_questions.filter(selected_index__isnull=True).exists():
        finish_attempt(attempt)
        completed = True
    return bool(recorded), completed


@transaction.atomic
def finish_attempt(attempt):
    locked = Attempt.objects.select_for_update().get(pk=attempt.pk)
    if locked.status == Attempt.Status.COMPLETED:
        return locked
    score = locked.attempt_questions.filter(selected_index=F("correct_index")).count()
    total = locked.attempt_questions.count()
    locked.status = Attempt.Status.COMPLETED
    locked.score = score
    locked.total = total
    locked.completed_at = timezone.now()
    locked.save(update_fields=["status", "score", "total", "completed_at"])
    return locked
