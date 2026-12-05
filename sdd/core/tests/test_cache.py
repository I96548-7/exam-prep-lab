from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core import cache as cache_helpers
from core import services
from core.models import Attempt, Question, Topic

User = get_user_model()

PASSWORD = "StrongPass123!"


class CacheHitTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("student", password=PASSWORD)
        self.topic = Topic.objects.create(title="Первая тема")

    def make_attempt(self, score=5):
        return Attempt.objects.create(
            user=self.user,
            topic=self.topic,
            topic_title=self.topic.title,
            status=Attempt.Status.COMPLETED,
            score=score,
            total=10,
            completed_at=timezone.now(),
        )

    def test_leaderboard_second_read_uses_cache(self):
        self.make_attempt()
        with self.assertNumQueries(1):
            services.get_leaderboard(self.topic)
        with self.assertNumQueries(0):
            services.get_leaderboard(self.topic)

    def test_topics_page_served_from_cache_until_invalidated(self):
        self.client.force_login(self.user)
        self.client.get(reverse("core:topics"))
        Topic.objects.filter(pk=self.topic.pk).update(title="Обновлённая тема")
        response = self.client.get(reverse("core:topics"))
        self.assertNotContains(response, "Обновлённая тема")
        self.assertContains(response, "Первая тема")
        self.topic.refresh_from_db()
        self.topic.save()
        response = self.client.get(reverse("core:topics"))
        self.assertContains(response, "Обновлённая тема")


class CacheInvalidationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("student", password=PASSWORD)
        self.topic = Topic.objects.create(title="Тема")

    def make_attempt(self, score=5):
        return Attempt.objects.create(
            user=self.user,
            topic=self.topic,
            topic_title=self.topic.title,
            status=Attempt.Status.COMPLETED,
            score=score,
            total=10,
            completed_at=timezone.now(),
        )

    def test_topic_save_invalidates_topics_and_leaderboard(self):
        services.get_leaderboard(self.topic)
        cache.set(cache_helpers.TOPICS_LIST_KEY, [{"id": self.topic.pk}])
        self.topic.title = "Новое название"
        self.topic.save()
        self.assertIsNone(cache.get(cache_helpers.TOPICS_LIST_KEY))
        self.assertIsNone(
            cache.get(cache_helpers.leaderboard_key(self.topic.pk))
        )

    def test_question_save_invalidates_topics_list(self):
        cache.set(cache_helpers.TOPICS_LIST_KEY, [{"id": self.topic.pk}])
        Question.objects.create(topic=self.topic, text="Новый вопрос")
        self.assertIsNone(cache.get(cache_helpers.TOPICS_LIST_KEY))

    def test_attempt_save_invalidates_leaderboard_and_user_best(self):
        services.get_leaderboard(self.topic)
        services.get_user_best(self.user)
        self.make_attempt(score=7)
        self.assertIsNone(
            cache.get(cache_helpers.leaderboard_key(self.topic.pk))
        )
        self.assertIsNone(cache.get(cache_helpers.user_best_key(self.user.pk)))
        self.assertEqual(services.get_leaderboard(self.topic)[0]["score"], 7)

    def test_attempt_delete_invalidates_leaderboard(self):
        attempt = self.make_attempt()
        services.get_leaderboard(self.topic)
        attempt.delete()
        self.assertIsNone(
            cache.get(cache_helpers.leaderboard_key(self.topic.pk))
        )
        self.assertEqual(services.get_leaderboard(self.topic), [])


class CacheFallbackTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("student", password=PASSWORD)
        self.topic = Topic.objects.create(title="Тема")

    def test_pages_read_from_database_when_cache_is_down(self):
        Attempt.objects.create(
            user=self.user,
            topic=self.topic,
            topic_title=self.topic.title,
            status=Attempt.Status.COMPLETED,
            score=5,
            total=10,
            completed_at=timezone.now(),
        )
        self.client.force_login(self.user)
        with mock.patch.object(
            cache, "get", side_effect=ConnectionError("valkey is down")
        ), mock.patch.object(
            cache, "set", side_effect=ConnectionError("valkey is down")
        ), mock.patch.object(
            cache, "delete", side_effect=ConnectionError("valkey is down")
        ), self.assertLogs("core.cache", level="ERROR"):
            topics_response = self.client.get(reverse("core:topics"))
            leaderboard_response = self.client.get(
                reverse("core:leaderboard", args=[self.topic.pk])
            )
        self.assertEqual(topics_response.status_code, 200)
        self.assertContains(topics_response, "Тема")
        self.assertEqual(leaderboard_response.status_code, 200)
        self.assertContains(leaderboard_response, "student")
