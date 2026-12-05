from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import Attempt, AttemptQuestion, Topic

User = get_user_model()

PASSWORD = "StrongPass123!"


def make_completed_attempt(user, topic, title="Тема", score=1, total=1):
    attempt = Attempt.objects.create(
        user=user,
        topic=topic,
        topic_title=title,
        status=Attempt.Status.COMPLETED,
        score=score,
        total=total,
        completed_at=timezone.now(),
    )
    AttemptQuestion.objects.create(
        attempt=attempt,
        position=0,
        question_text="Вопрос?",
        options=["А", "Б"],
        correct_index=0,
        selected_index=0,
        answered_at=timezone.now(),
    )
    return attempt


class AttemptPrivacyTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", password=PASSWORD)
        self.other = User.objects.create_user("other", password=PASSWORD)
        self.topic = Topic.objects.create(title="Тема")
        self.attempt = make_completed_attempt(self.owner, self.topic)

    def test_owner_can_open_result(self):
        self.client.force_login(self.owner)
        response = self.client.get(
            reverse("core:result", args=[self.attempt.pk])
        )
        self.assertEqual(response.status_code, 200)

    def test_foreign_attempt_returns_404(self):
        self.client.force_login(self.other)
        urls = [
            reverse("core:attempt", args=[self.attempt.pk]),
            reverse("core:question", args=[self.attempt.pk, 0]),
            reverse("core:result", args=[self.attempt.pk]),
        ]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 404)
        response = self.client.post(
            reverse("core:answer", args=[self.attempt.pk, 0]), {"option": 1}
        )
        self.assertEqual(response.status_code, 404)

    def test_anonymous_redirected_to_login(self):
        response = self.client.get(
            reverse("core:result", args=[self.attempt.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)


class MyResultsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("student", password=PASSWORD)
        self.topic = Topic.objects.create(title="Тема")

    def test_lists_only_own_completed_attempts_sorted_desc(self):
        first = make_completed_attempt(self.user, self.topic, "Первая")
        second = make_completed_attempt(self.user, self.topic, "Вторая")
        Attempt.objects.create(
            user=self.user,
            topic=self.topic,
            topic_title="Незавершённая",
            status=Attempt.Status.IN_PROGRESS,
        )
        other_user = User.objects.create_user("other", password=PASSWORD)
        make_completed_attempt(other_user, self.topic, "Чужая")
        self.client.force_login(self.user)
        response = self.client.get(reverse("core:my_results"))
        attempts = list(response.context["attempts"])
        self.assertEqual([attempt.pk for attempt in attempts], [second.pk, first.pk])
        self.assertNotContains(response, "Чужая")
        self.assertNotContains(response, "Незавершённая")

    def test_empty_state(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("core:my_results"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "пока нет завершённых попыток")
