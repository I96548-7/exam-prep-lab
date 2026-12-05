from django.contrib import admin, messages
from django.core.management import call_command

from .forms import AnswerOptionInlineFormSet
from .models import AnswerOption, Question, Topic


class AnswerOptionInline(admin.TabularInline):
    model = AnswerOption
    formset = AnswerOptionInlineFormSet
    extra = 4
    fields = ("order", "text", "is_correct")


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ("title", "question_count", "created_at")
    search_fields = ("title",)
    actions = ("load_demo_data",)

    @admin.display(description="Вопросов")
    def question_count(self, obj):
        return obj.questions.count()

    @admin.action(description="Загрузить демо-данные")
    def load_demo_data(self, request, queryset):
        call_command("seed_demo")
        self.message_user(request, "Демо-данные загружены.", messages.SUCCESS)


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("text", "topic", "created_at")
    list_filter = ("topic",)
    search_fields = ("text",)
    inlines = (AnswerOptionInline,)
