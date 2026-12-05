from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from . import cache as cache_helpers
from .models import AnswerOption, Attempt, Question, Topic


@receiver([post_save, post_delete], sender=Topic)
def topic_changed(sender, instance, **kwargs):
    cache_helpers.invalidate_topic(instance.pk)


@receiver([post_save, post_delete], sender=Question)
def question_changed(sender, instance, **kwargs):
    cache_helpers.invalidate_topic(instance.topic_id)


@receiver([post_save, post_delete], sender=AnswerOption)
def answer_option_changed(sender, instance, **kwargs):
    topic_id = (
        Question.objects.filter(pk=instance.question_id)
        .values_list("topic_id", flat=True)
        .first()
    )
    cache_helpers.invalidate_topic(topic_id)


@receiver([post_save, post_delete], sender=Attempt)
def attempt_changed(sender, instance, **kwargs):
    cache_helpers.invalidate_attempt(instance.topic_id, instance.user_id)
