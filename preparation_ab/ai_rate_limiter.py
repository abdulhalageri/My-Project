
"""Shared rate limiting for PlacementHub AI features."""

import logging

from django.core.cache import cache
from django.utils.crypto import salted_hmac


logger = logging.getLogger(__name__)


AI_RATE_LIMIT_WINDOW_SECONDS = 3600


AI_RATE_LIMITS = {
    "coding_evaluation": 20,
    "coding_generation": 10,
    "assessment_feedback": 20,
    "interview_evaluation": 10,
    "resume_analysis": 5,
    "career_recommendations": 5,
}


def build_ai_rate_limit_key(user_id, feature):
    """Build an isolated cache key for a user and AI feature."""

    digest = salted_hmac(
        "placementhub.ai.rate_limit",
        f"{user_id}:{feature}",
        algorithm="sha256",
    ).hexdigest()

    return f"ai_rate_limit:{digest}"


def check_ai_rate_limit(user_id, feature):
    """
    Reserve one AI request.

    Returns True when the request is allowed.
    Returns False when the limit is exceeded or
    the cache is unavailable.
    """

    if feature not in AI_RATE_LIMITS:
        raise ValueError("Unknown AI feature.")

    if type(user_id) is not int or user_id <= 0:
        raise ValueError("Invalid user ID.")

    limit = AI_RATE_LIMITS[feature]

    key = build_ai_rate_limit_key(
        user_id,
        feature,
    )

    try:
        # Start a new rate-limit window.
        if cache.add(
            key,
            1,
            timeout=AI_RATE_LIMIT_WINDOW_SECONDS,
        ):
            return True

        try:
            count = cache.incr(key)

        except ValueError:
            # The previous window may have expired
            # between cache.add() and cache.incr().
            if cache.add(
                key,
                1,
                timeout=AI_RATE_LIMIT_WINDOW_SECONDS,
            ):
                return True

            count = cache.incr(key)

        return count <= limit

    except Exception:
        # Fail closed to protect external AI resources
        # when the rate-limit cache is unavailable.
        logger.exception(
            "AI rate limiter unavailable: feature=%s",
            feature,
        )

        return False
