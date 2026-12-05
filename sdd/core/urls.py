from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("topics/", views.topics, name="topics"),
    path("topics/<int:topic_id>/", views.topic_detail, name="topic_detail"),
    path(
        "topics/<int:topic_id>/leaderboard/",
        views.leaderboard,
        name="leaderboard",
    ),
    path("topics/<int:topic_id>/start/", views.start_attempt, name="start_attempt"),
    path("attempts/<int:attempt_id>/", views.attempt_entry, name="attempt"),
    path(
        "attempts/<int:attempt_id>/question/<int:position>/",
        views.question,
        name="question",
    ),
    path(
        "attempts/<int:attempt_id>/answer/<int:position>/",
        views.answer,
        name="answer",
    ),
    path("attempts/<int:attempt_id>/result/", views.result, name="result"),
    path("my-results/", views.my_results, name="my_results"),
]
