from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import cache as cache_helpers
from . import services
from .forms import RegisterForm
from .models import Attempt, Topic


def get_owned_attempt(request, attempt_id):
    return get_object_or_404(Attempt, pk=attempt_id, user=request.user)


def next_unanswered_position(attempt):
    return (
        attempt.attempt_questions.filter(selected_index__isnull=True)
        .order_by("position")
        .values_list("position", flat=True)
        .first()
    )


@login_required
def home(request):
    return redirect("core:topics")


def register(request):
    if request.user.is_authenticated:
        return redirect("core:topics")
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(
                request, "Аккаунт создан. Теперь войдите под новыми данными."
            )
            return redirect("login")
    else:
        form = RegisterForm()
    return render(request, "registration/register.html", {"form": form})


@login_required
def topics(request):
    def compute_topics():
        rows = Topic.objects.annotate(num_questions=Count("questions"))
        return [
            {
                "id": topic.id,
                "title": topic.title,
                "description": topic.description,
                "question_count": topic.num_questions,
            }
            for topic in rows
        ]

    topic_list = cache_helpers.get_or_compute(
        cache_helpers.TOPICS_LIST_KEY, compute_topics
    )
    user_best = services.get_user_best(request.user)
    topics_with_best = [
        {**topic, "user_best": user_best.get(topic["id"])} for topic in topic_list
    ]
    return render(request, "core/topics.html", {"topics": topics_with_best})


@login_required
def topic_detail(request, topic_id):
    topic = get_object_or_404(Topic, pk=topic_id)
    return render(
        request,
        "core/topics.html",
        {
            "topics": [],
            "topic": topic,
            "best_results": services.get_best_results(topic),
        },
    )


@login_required
def leaderboard(request, topic_id):
    topic = get_object_or_404(Topic, pk=topic_id)
    return render(
        request,
        "core/leaderboard.html",
        {"topic": topic, "entries": services.get_leaderboard(topic)},
    )


@login_required
@require_POST
def start_attempt(request, topic_id):
    topic = get_object_or_404(Topic, pk=topic_id)
    try:
        attempt = services.start_attempt(request.user, topic)
    except services.EmptyTopicError:
        messages.warning(request, "В этой теме пока нет вопросов.")
        return redirect("core:topic_detail", topic_id=topic.pk)
    return redirect("core:attempt", attempt_id=attempt.pk)


@login_required
def attempt_entry(request, attempt_id):
    attempt = get_owned_attempt(request, attempt_id)
    if attempt.status == Attempt.Status.COMPLETED:
        return redirect("core:result", attempt_id=attempt.pk)
    position = next_unanswered_position(attempt)
    if position is None:
        services.finish_attempt(attempt)
        return redirect("core:result", attempt_id=attempt.pk)
    return redirect("core:question", attempt_id=attempt.pk, position=position)


@login_required
def question(request, attempt_id, position):
    attempt = get_owned_attempt(request, attempt_id)
    if attempt.status == Attempt.Status.COMPLETED:
        return redirect("core:result", attempt_id=attempt.pk)
    attempt_question = get_object_or_404(attempt.attempt_questions, position=position)
    if attempt_question.selected_index is not None:
        target = next_unanswered_position(attempt)
        if target is None:
            return redirect("core:result", attempt_id=attempt.pk)
        return redirect("core:question", attempt_id=attempt.pk, position=target)
    current = next_unanswered_position(attempt)
    if current is not None and position != current:
        return redirect("core:question", attempt_id=attempt.pk, position=current)
    return render(
        request,
        "core/quiz.html",
        {
            "attempt": attempt,
            "question": attempt_question,
            "options": list(enumerate(attempt_question.options)),
        },
    )


@login_required
@require_POST
def answer(request, attempt_id, position):
    attempt = get_owned_attempt(request, attempt_id)
    if attempt.status == Attempt.Status.COMPLETED:
        return redirect("core:result", attempt_id=attempt.pk)
    get_object_or_404(attempt.attempt_questions, position=position)
    raw_option = request.POST.get("option")
    try:
        option_index = int(raw_option)
    except (TypeError, ValueError):
        return HttpResponseBadRequest("Недопустимый вариант ответа.")
    try:
        recorded, completed = services.answer_question(attempt, position, option_index)
    except services.InvalidOptionError:
        return HttpResponseBadRequest("Недопустимый вариант ответа.")
    if not recorded:
        messages.info(request, "Ответ на этот вопрос уже зафиксирован.")
    if completed:
        return redirect("core:result", attempt_id=attempt.pk)
    target = next_unanswered_position(attempt)
    if target is None:
        services.finish_attempt(attempt)
        return redirect("core:result", attempt_id=attempt.pk)
    return redirect("core:question", attempt_id=attempt.pk, position=target)


@login_required
def my_results(request):
    attempts = request.user.attempts.filter(
        status=Attempt.Status.COMPLETED
    ).order_by("-started_at")
    return render(request, "core/my_results.html", {"attempts": attempts})


@login_required
def result(request, attempt_id):
    attempt = get_owned_attempt(request, attempt_id)
    if attempt.status != Attempt.Status.COMPLETED:
        return redirect("core:attempt", attempt_id=attempt.pk)
    questions = []
    for attempt_question in attempt.attempt_questions.all():
        selected = (
            attempt_question.options[attempt_question.selected_index]
            if attempt_question.selected_index is not None
            else None
        )
        questions.append(
            {
                "position": attempt_question.position,
                "text": attempt_question.question_text,
                "selected": selected,
                "correct": attempt_question.options[attempt_question.correct_index],
                "is_correct": attempt_question.selected_index
                == attempt_question.correct_index,
            }
        )
    return render(
        request,
        "core/result.html",
        {"attempt": attempt, "questions": questions},
    )
