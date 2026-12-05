from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from core.models import AnswerOption, Question, Topic


class DemoDataTests(TestCase):
    def seed(self):
        call_command("seed_demo", stdout=StringIO())

    def test_seed_creates_three_topics_with_twelve_valid_questions(self):
        self.seed()
        self.assertEqual(Topic.objects.count(), 3)
        for topic in Topic.objects.all():
            self.assertEqual(topic.questions.count(), 12)
            for question in topic.questions.all():
                options = question.options.all()
                self.assertGreaterEqual(options.count(), 2)
                self.assertLessEqual(options.count(), 6)
                self.assertEqual(options.filter(is_correct=True).count(), 1)

    def test_seed_is_idempotent(self):
        self.seed()
        counts = (
            Topic.objects.count(),
            Question.objects.count(),
            AnswerOption.objects.count(),
        )
        self.seed()
        self.assertEqual(
            counts,
            (
                Topic.objects.count(),
                Question.objects.count(),
                AnswerOption.objects.count(),
            ),
        )
        self.assertEqual(Topic.objects.count(), 3)
        self.assertEqual(Question.objects.count(), 36)
