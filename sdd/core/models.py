from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class Topic(models.Model):
    title = models.CharField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return self.title


class Question(models.Model):
    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, related_name="questions")
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.text[:80]


class AnswerOption(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="options")
    order = models.PositiveSmallIntegerField()
    text = models.CharField(max_length=500)
    is_correct = models.BooleanField(default=False)

    class Meta:
        ordering = ["order"]
        constraints = [
            models.UniqueConstraint(
                fields=["question", "order"],
                name="uniq_option_order_per_question",
            ),
            models.UniqueConstraint(
                fields=["question"],
                condition=Q(is_correct=True),
                name="one_correct_option_per_question",
            ),
            models.CheckConstraint(
                condition=Q(order__gte=0) & Q(order__lte=5),
                name="option_order_between_0_and_5",
            ),
        ]

    def __str__(self):
        return self.text[:80]


class Attempt(models.Model):
    class Status(models.TextChoices):
        IN_PROGRESS = "in_progress", "В процессе"
        COMPLETED = "completed", "Завершена"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="attempts",
    )
    topic = models.ForeignKey(
        Topic,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attempts",
    )
    topic_title = models.CharField(max_length=200)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.IN_PROGRESS,
    )
    score = models.PositiveSmallIntegerField(default=0)
    total = models.PositiveSmallIntegerField(default=0)
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["user", "-started_at"], name="attempt_user_started_idx"),
            models.Index(
                fields=["topic", "status", "score", "completed_at"],
                name="attempt_topic_lb_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["in_progress", "completed"]),
                name="attempt_status_valid",
            ),
        ]

    def __str__(self):
        return f"{self.topic_title} ({self.user})"

    def save(self, *args, **kwargs):
        if self.pk:
            previous_status = (
                type(self)
                .objects.filter(pk=self.pk)
                .values_list("status", flat=True)
                .first()
            )
            if previous_status == self.Status.COMPLETED:
                raise ValidationError("Завершённая попытка неизменяема.")
        super().save(*args, **kwargs)


class AttemptQuestion(models.Model):
    attempt = models.ForeignKey(
        Attempt,
        on_delete=models.CASCADE,
        related_name="attempt_questions",
    )
    position = models.PositiveSmallIntegerField()
    question_text = models.TextField()
    options = models.JSONField()
    correct_index = models.PositiveSmallIntegerField()
    selected_index = models.PositiveSmallIntegerField(null=True, blank=True)
    answered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["attempt", "position"],
                name="uniq_attempt_question_position",
            ),
            models.CheckConstraint(
                condition=Q(correct_index__gte=0),
                name="attempt_question_correct_index_gte_0",
            ),
            models.CheckConstraint(
                condition=Q(selected_index__isnull=True) | Q(selected_index__gte=0),
                name="attempt_question_selected_index_gte_0",
            ),
        ]

    def __str__(self):
        return f"{self.attempt_id}:{self.position}"

    def save(self, *args, **kwargs):
        if self.pk:
            previous = (
                type(self)
                .objects.filter(pk=self.pk)
                .values("selected_index", "attempt__status")
                .first()
            )
            if previous:
                if previous["attempt__status"] == Attempt.Status.COMPLETED:
                    raise ValidationError("Снимок завершённой попытки неизменяем.")
                if (
                    previous["selected_index"] is not None
                    and self.selected_index != previous["selected_index"]
                ):
                    raise ValidationError("Ответ на вопрос уже зафиксирован.")
        super().save(*args, **kwargs)
