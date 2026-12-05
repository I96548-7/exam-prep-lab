from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core import services
from core.models import Attempt, Topic

User = get_user_model()

PASSWORD = "StrongPass123!"


class LeaderboardTests(TestCase):
    def setUp(self):
        self.topic = Topic.objects.create(title="Тема")
        self.student = User.objects.create_user("student", password=PASSWORD)
        self.other = User.objects.create_user("other", password=PASSWORD)

    def make_attempt(self, user, score, total=10, completed_at=None, status=None):
        return Attempt.objects.create(
            user=user,
            topic=self.topic,
            topic_title=self.topic.title,
            status=status or Attempt.Status.COMPLETED,
            score=score,
            total=total,
            completed_at=completed_at or timezone.now(),
        )

    def test_best_result_per_user(self):
        self.make_attempt(self.student, 5)
        self.make_attempt(self.student, 9)
        self.make_attempt(self.other, 7)
        entries = services.get_leaderboard(self.topic)
        self.assertEqual(len(entries), 2)
        by_name = {entry["username"]: entry for entry in entries}
        self.assertEqual(by_name["student"]["score"], 9)
        self.assertEqual(by_name["other"]["score"], 7)
        self.assertEqual([entry["username"] for entry in entries], ["student", "other"])

    def test_in_progress_attempts_excluded(self):
        self.make_attempt(
            self.student, 0, status=Attempt.Status.IN_PROGRESS, completed_at=None
        )
        self.assertEqual(services.get_leaderboard(self.topic), [])

    def test_current_user_present_on_page(self):
        self.make_attempt(self.student, 5)
        self.client.force_login(self.student)
        response = self.client.get(
            reverse("core:leaderboard", args=[self.topic.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "student")
        self.assertContains(response, "5 из 10")

    def test_tie_break_by_earlier_completion(self):
        now = timezone.now()
        self.make_attempt(self.other, 8, completed_at=now)
        self.make_attempt(self.student, 8, completed_at=now - timedelta(minutes=10))
        entries = services.get_leaderboard(self.topic)
        self.assertEqual(
            [entry["username"] for entry in entries], ["student", "other"]
        )

    def test_empty_state(self):
        self.client.force_login(self.student)
        response = self.client.get(
            reverse("core:leaderboard", args=[self.topic.pk])
        )
        self.assertContains(response, "Пока никто не прошёл")

    def test_leaderboard_updated_after_new_attempt(self):
        self.client.force_login(self.student)
        self.make_attempt(self.student, 4)
        self.assertEqual(services.get_leaderboard(self.topic)[0]["score"], 4)
        self.make_attempt(self.student, 10)
        self.assertEqual(services.get_leaderboard(self.topic)[0]["score"], 10)

    def test_unknown_topic_returns_404(self):
        self.client.force_login(self.student)
        response = self.client.get(
            reverse("core:leaderboard", args=[999999])
        )
        self.assertEqual(response.status_code, 404)
