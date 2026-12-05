from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from core.models import AnswerOption, Attempt, Question, Topic

User = get_user_model()


def make_question(topic, text, correct=0, options=4):
    question = Question.objects.create(topic=topic, text=text)
    for order in range(options):
        AnswerOption.objects.create(
            question=question,
            order=order,
            text=f"Вариант {order}",
            is_correct=(order == correct),
        )
    return question


class QuizFlowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("student", password="Pass12345!")
        self.topic = Topic.objects.create(title="Тема", description="Описание")
        for index in range(12):
            make_question(self.topic, f"Вопрос {index}")
        self.client.force_login(self.user)

    def start(self, topic=None):
        return self.client.post(
            reverse("core:start_attempt", args=[(topic or self.topic).pk])
        )

    def test_start_creates_attempt_with_ten_random_questions(self):
        response = self.start()
        attempt = Attempt.objects.get(user=self.user)
        self.assertRedirects(
            response,
            reverse("core:attempt", args=[attempt.pk]),
            fetch_redirect_response=False,
        )
        self.assertEqual(attempt.attempt_questions.count(), 10)
        self.assertEqual(attempt.total, 10)
        self.assertEqual(attempt.status, Attempt.Status.IN_PROGRESS)
        positions = list(
            attempt.attempt_questions.values_list("position", flat=True)
        )
        self.assertEqual(positions, list(range(10)))

    def test_start_uses_all_questions_when_fewer_than_ten(self):
        small = Topic.objects.create(title="Малая тема")
        for index in range(3):
            make_question(small, f"Малый вопрос {index}")
        self.start(topic=small)
        attempt = Attempt.objects.get(user=self.user, topic=small)
        self.assertEqual(attempt.attempt_questions.count(), 3)
        self.assertEqual(attempt.total, 3)

    def test_start_empty_topic_shows_message_and_creates_nothing(self):
        empty = Topic.objects.create(title="Пустая тема")
        response = self.start(topic=empty)
        self.assertRedirects(
            response, reverse("core:topic_detail", args=[empty.pk])
        )
        self.assertFalse(Attempt.objects.filter(topic=empty).exists())

    def test_progress_indicator(self):
        self.start()
        attempt = Attempt.objects.get(user=self.user)
        response = self.client.get(
            reverse("core:question", args=[attempt.pk, 0])
        )
        self.assertContains(response, "Вопрос 1 из 10")

    def test_answer_is_recorded_only_once(self):
        self.start()
        attempt = Attempt.objects.get(user=self.user)
        attempt_question = attempt.attempt_questions.get(position=0)
        self.client.post(
            reverse("core:answer", args=[attempt.pk, 0]), {"option": 1}
        )
        attempt_question.refresh_from_db()
        self.assertEqual(attempt_question.selected_index, 1)
        self.client.post(
            reverse("core:answer", args=[attempt.pk, 0]), {"option": 3}
        )
        attempt_question.refresh_from_db()
        self.assertEqual(attempt_question.selected_index, 1)

    def test_invalid_option_index_rejected(self):
        self.start()
        attempt = Attempt.objects.get(user=self.user)
        for bad_option in ("99", "-1", "abc"):
            response = self.client.post(
                reverse("core:answer", args=[attempt.pk, 0]),
                {"option": bad_option},
            )
            self.assertEqual(response.status_code, 400)
        attempt_question = attempt.attempt_questions.get(position=0)
        self.assertIsNone(attempt_question.selected_index)

    def test_answered_question_redirects_forward(self):
        self.start()
        attempt = Attempt.objects.get(user=self.user)
        self.client.post(
            reverse("core:answer", args=[attempt.pk, 0]), {"option": 0}
        )
        response = self.client.get(
            reverse("core:question", args=[attempt.pk, 0])
        )
        self.assertRedirects(
            response, reverse("core:question", args=[attempt.pk, 1])
        )

    def test_completing_all_questions_creates_result(self):
        self.start()
        attempt = Attempt.objects.get(user=self.user)
        for position in range(attempt.total):
            self.client.post(
                reverse("core:answer", args=[attempt.pk, position]),
                {"option": 0},
            )
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, Attempt.Status.COMPLETED)
        self.assertIsNotNone(attempt.completed_at)
        self.assertEqual(attempt.score, attempt.total)
        response = self.client.get(reverse("core:result", args=[attempt.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Правильных ответов")

    def test_result_page_redirects_in_progress_attempt(self):
        self.start()
        attempt = Attempt.objects.get(user=self.user)
        response = self.client.get(reverse("core:result", args=[attempt.pk]))
        self.assertRedirects(
            response,
            reverse("core:attempt", args=[attempt.pk]),
            fetch_redirect_response=False,
        )
