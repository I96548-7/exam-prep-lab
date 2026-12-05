import logging

from django.core.cache import cache

logger = logging.getLogger("core.cache")

TOPICS_LIST_KEY = "topics:list"


def leaderboard_key(topic_id):
    return f"leaderboard:{topic_id}"


def best_results_key(topic_id):
    return f"best_results:{topic_id}"


def user_best_key(user_id):
    return f"user_best:{user_id}"


def safe_get(key):
    try:
        return cache.get(key)
    except Exception:
        logger.exception("Cache read failed for key %s", key)
        return None


def safe_set(key, value, timeout=None):
    try:
        cache.set(key, value, timeout)
    except Exception:
        logger.exception("Cache write failed for key %s", key)


def safe_delete(key):
    try:
        cache.delete(key)
    except Exception:
        logger.exception("Cache delete failed for key %s", key)


def get_or_compute(key, compute, timeout=None):
    value = safe_get(key)
    if value is not None:
        return value
    value = compute()
    safe_set(key, value, timeout)
    return value


def invalidate_topic(topic_id):
    safe_delete(TOPICS_LIST_KEY)
    if topic_id is not None:
        safe_delete(leaderboard_key(topic_id))
        safe_delete(best_results_key(topic_id))


def invalidate_attempt(topic_id, user_id):
    if topic_id is not None:
        safe_delete(leaderboard_key(topic_id))
        safe_delete(best_results_key(topic_id))
    if user_id is not None:
        safe_delete(user_best_key(user_id))
