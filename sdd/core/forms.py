from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import transaction
from django.forms.models import BaseInlineFormSet

from .models import AnswerOption


class BootstrapFormMixin:
    def _apply_bootstrap(self):
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")


class RegisterForm(BootstrapFormMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap()


class BootstrapAuthenticationForm(BootstrapFormMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._apply_bootstrap()


class AnswerOptionInlineFormSet(BaseInlineFormSet):
    def _active_forms(self):
        return [
            form
            for form in self.forms
            if getattr(form, "cleaned_data", None)
            and not form.cleaned_data.get("DELETE")
            and form.cleaned_data.get("text")
        ]

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        forms = self._active_forms()
        total = len(forms)
        correct = sum(1 for form in forms if form.cleaned_data.get("is_correct"))
        if total < 2 or total > 6:
            raise ValidationError(
                "У вопроса должно быть от 2 до 6 вариантов ответа."
            )
        if correct != 1:
            raise ValidationError(
                "У вопроса должен быть ровно один правильный вариант ответа."
            )

    def save(self, commit=True):
        with transaction.atomic():
            correct_forms = [
                form
                for form in self._active_forms()
                if form.cleaned_data.get("is_correct")
            ]
            for form in correct_forms:
                question_id = form.instance.question_id or self.instance.pk
                if not question_id:
                    continue
                conflicts = AnswerOption.objects.filter(
                    question_id=question_id, is_correct=True
                )
                if form.instance.pk:
                    conflicts = conflicts.exclude(pk=form.instance.pk)
                conflicts.update(is_correct=False)
            saved = super().save(commit=commit)
            if commit:
                for form in correct_forms:
                    if form.instance.pk:
                        AnswerOption.objects.filter(pk=form.instance.pk).update(
                            is_correct=True
                        )
                        form.instance.is_correct = True
            return saved
