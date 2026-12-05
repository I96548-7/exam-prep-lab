from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import DatabaseError, IntegrityError, transaction
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from core import services
from core.models import AnswerOption, Attempt, AttemptQuestion, Question, Topic

User = get_user_model()

PASSWORD = "StrongPass123!"


def create_question(topic, text="Вопрос", correct=0, option_count=2):
    question = Question.objects.create(topic=topic, text=text)
    for order in range(option_count):
        AnswerOption.objects.create(
            question=question,
            order=order,
            text=f"Вариант {order}",
            is_correct=(order == correct),
        )
    return question


class OptionConstraintTests(TestCase):
    def setUp(self):
        self.topic = Topic.objects.create(title="Тема")
        self.question = create_question(self.topic)

    def test_order_must_be_unique_per_question(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AnswerOption.objects.create(
                    question=self.question,
                    order=0,
                    text="Дубль порядка",
                    is_correct=False,
                )

    def test_only_one_correct_option_allowed(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AnswerOption.objects.create(
                    question=self.question,
                    order=5,
                    text="Второй правильный",
                    is_correct=True,
                )

    def test_order_must_be_between_zero_and_five(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AnswerOption.objects.create(
                    question=self.question,
                    order=6,
                    text="Вне диапазона",
                    is_correct=False,
                )


class DeferredQuestionOptionsTriggerTests(TransactionTestCase):
    def setUp(self):
        self.topic = Topic.objects.create(title="Тема")

    def test_question_with_single_option_is_rejected_on_commit(self):
        question = Question.objects.create(topic=self.topic, text="Один вариант")
        with self.assertRaises(DatabaseError):
            with transaction.atomic():
                AnswerOption.objects.create(
                    question=question,
                    order=0,
                    text="Единственный",
                    is_correct=True,
                )

    def test_question_without_correct_option_is_rejected_on_commit(self):
        question = Question.objects.create(topic=self.topic, text="Без правильного")
        with self.assertRaises(DatabaseError):
            with transaction.atomic():
                AnswerOption.objects.create(
                    question=question, order=0, text="А", is_correct=False
                )
                AnswerOption.objects.create(
                    question=question, order=1, text="Б", is_correct=False
                )

    def test_valid_question_commits(self):
        with transaction.atomic():
            question = Question.objects.create(topic=self.topic, text="Корректный")
            AnswerOption.objects.create(
                question=question, order=0, text="А", is_correct=True
            )
            AnswerOption.objects.create(
                question=question, order=1, text="Б", is_correct=False
            )
        self.assertEqual(AnswerOption.objects.filter(question=question).count(), 2)

    def test_deleting_the_only_correct_option_is_rejected(self):
        with transaction.atomic():
            question = Question.objects.create(topic=self.topic, text="Удаление")
            correct = AnswerOption.objects.create(
                question=question, order=0, text="А", is_correct=True
            )
            AnswerOption.objects.create(
                question=question, order=1, text="Б", is_correct=False
            )
        with self.assertRaises(DatabaseError):
            with transaction.atomic():
                correct.delete()

    def test_deleting_question_cascades_options_without_error(self):
        with transaction.atomic():
            question = Question.objects.create(topic=self.topic, text="Каскад")
            AnswerOption.objects.create(
                question=question, order=0, text="А", is_correct=True
            )
            AnswerOption.objects.create(
                question=question, order=1, text="Б", is_correct=False
            )
        question.delete()
        self.assertEqual(AnswerOption.objects.count(), 0)


class SnapshotImmutabilityTests(TransactionTestCase):
    def setUp(self):
        self.user = User.objects.create_user("student", password=PASSWORD)
        self.topic = Topic.objects.create(title="Тема")
        with transaction.atomic():
            self.question = Question.objects.create(
                topic=self.topic, text="Вопрос"
            )
            AnswerOption.objects.create(
                question=self.question, order=0, text="А", is_correct=True
            )
            AnswerOption.objects.create(
                question=self.question, order=1, text="Б", is_correct=False
            )
        self.attempt = Attempt.objects.create(
            user=self.user,
            topic=self.topic,
            topic_title=self.topic.title,
            status=Attempt.Status.COMPLETED,
            score=1,
            total=1,
            completed_at=timezone.now(),
        )
        self.attempt_question = AttemptQuestion.objects.create(
            attempt=self.attempt,
            position=0,
            question_text="Вопрос",
            options=["А", "Б"],
            correct_index=0,
            selected_index=0,
            answered_at=timezone.now(),
        )

    def test_completed_attempt_score_cannot_be_updated(self):
        with self.assertRaises(DatabaseError):
            with transaction.atomic():
                Attempt.objects.filter(pk=self.attempt.pk).update(score=5)

    def test_completed_attempt_topic_title_cannot_be_updated(self):
        with self.assertRaises(DatabaseError):
            with transaction.atomic():
                Attempt.objects.filter(pk=self.attempt.pk).update(
                    topic_title="Другая тема"
                )

    def test_completed_attempt_question_snapshot_cannot_be_updated(self):
        with self.assertRaises(DatabaseError):
            with transaction.atomic():
                AttemptQuestion.objects.filter(pk=self.attempt_question.pk).update(
                    question_text="Изменено"
                )

    def test_selected_index_cannot_be_rewritten_after_completion(self):
        with self.assertRaises(DatabaseError):
            with transaction.atomic():
                AttemptQuestion.objects.filter(pk=self.attempt_question.pk).update(
                    selected_index=1
                )

    def test_topic_deletion_keeps_attempt_title(self):
        self.topic.delete()
        self.attempt.refresh_from_db()
        self.assertIsNone(self.attempt.topic)
        self.assertEqual(self.attempt.topic_title, "Тема")


class ModelLevelImmutabilityTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("student", password=PASSWORD)

    def test_saving_completed_attempt_raises_validation_error(self):
        attempt = Attempt.objects.create(
            user=self.user,
            topic_title="Тема",
            status=Attempt.Status.COMPLETED,
            score=1,
            total=1,
            completed_at=timezone.now(),
        )
        with self.assertRaises(ValidationError):
            attempt.save()

    def test_rewriting_recorded_answer_raises_validation_error(self):
        attempt = Attempt.objects.create(
            user=self.user,
            topic_title="Тема",
            status=Attempt.Status.IN_PROGRESS,
        )
        attempt_question = AttemptQuestion.objects.create(
            attempt=attempt,
            position=0,
            question_text="Вопрос",
            options=["А", "Б"],
            correct_index=0,
            selected_index=0,
            answered_at=timezone.now(),
        )
        attempt_question.selected_index = 1
        with self.assertRaises(ValidationError):
            attempt_question.save()


class ServiceFlowTransactionTests(TransactionTestCase):
    def test_full_attempt_flow_persists_and_completes(self):
        user = User.objects.create_user("flow", password=PASSWORD)
        topic = Topic.objects.create(title="Поток")
        with transaction.atomic():
            question = Question.objects.create(topic=topic, text="Вопрос")
            AnswerOption.objects.create(
                question=question, order=0, text="А", is_correct=True
            )
            AnswerOption.objects.create(
                question=question, order=1, text="Б", is_correct=False
            )
        attempt = services.start_attempt(user, topic)
        recorded, completed = services.answer_question(attempt, 0, 0)
        self.assertTrue(recorded)
        self.assertTrue(completed)
        attempt.refresh_from_db()
        self.assertEqual(attempt.status, Attempt.Status.COMPLETED)
        self.assertEqual(attempt.score, 1)
        self.assertEqual(
            attempt.attempt_questions.get(position=0).selected_index, 0
        )


class AdminQuestionTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", password=PASSWORD)
        self.client.force_login(self.admin)
        self.topic = Topic.objects.create(title="Тема")

    def admin_payload(self, options, question=None, initial=0):
        payload = {
            "topic": self.topic.pk,
            "text": question.text if question else "Новый вопрос",
            "options-TOTAL_FORMS": str(len(options)),
            "options-INITIAL_FORMS": str(initial),
            "options-MIN_NUM_FORMS": "0",
            "options-MAX_NUM_FORMS": "1000",
        }
        for index, option in enumerate(options):
            payload[f"options-{index}-order"] = str(option.get("order", index))
            payload[f"options-{index}-text"] = option.get("text", f"Вариант {index}")
            payload[f"options-{index}-is_correct"] = (
                "on" if option.get("is_correct") else ""
            )
            if option.get("id"):
                payload[f"options-{index}-id"] = str(option["id"])
        return payload

    def test_admin_saves_valid_question(self):
        response = self.client.post(
            reverse("admin:core_question_add"),
            self.admin_payload(
                [
                    {"order": 0, "text": "А", "is_correct": True},
                    {"order": 1, "text": "Б", "is_correct": False},
                ]
            ),
        )
        self.assertEqual(response.status_code, 302)
        question = Question.objects.get()
        self.assertEqual(question.options.count(), 2)
        self.assertEqual(question.options.filter(is_correct=True).count(), 1)

    def test_admin_rejects_question_without_correct_option(self):
        response = self.client.post(
            reverse("admin:core_question_add"),
            self.admin_payload(
                [
                    {"order": 0, "text": "А", "is_correct": False},
                    {"order": 1, "text": "Б", "is_correct": False},
                ]
            ),
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Question.objects.exists())

    def test_admin_rejects_question_with_two_correct_options(self):
        response = self.client.post(
            reverse("admin:core_question_add"),
            self.admin_payload(
                [
                    {"order": 0, "text": "А", "is_correct": True},
                    {"order": 1, "text": "Б", "is_correct": True},
                ]
            ),
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Question.objects.exists())

    def test_admin_rejects_question_with_single_option(self):
        response = self.client.post(
            reverse("admin:core_question_add"),
            self.admin_payload([{"order": 0, "text": "А", "is_correct": True}]),
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Question.objects.exists())

    def test_admin_can_swap_correct_option(self):
        question = create_question(self.topic, option_count=2, correct=1)
        first, second = list(question.options.order_by("order"))
        response = self.client.post(
            reverse("admin:core_question_change", args=[question.pk]),
            self.admin_payload(
                [
                    {"id": first.pk, "order": 0, "text": first.text, "is_correct": True},
                    {"id": second.pk, "order": 1, "text": second.text, "is_correct": False},
                ],
                question=question,
                initial=2,
            ),
        )
        self.assertEqual(response.status_code, 302)
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertTrue(first.is_correct)
        self.assertFalse(second.is_correct)
