
"""Automated tests for shared AI rate limiting."""

from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase

from preparation_ab.ai_rate_limiter import (
    AI_RATE_LIMITS,
    AI_RATE_LIMIT_WINDOW_SECONDS,
    build_ai_rate_limit_key,
    check_ai_rate_limit,
)


class AIRateLimiterTests(SimpleTestCase):

    def setUp(self):
        cache.clear()
        self.user_id = 1001
        self.feature = "coding_evaluation"

    def tearDown(self):
        cache.clear()

    def exhaust_limit(self, user_id, feature):
        for _ in range(AI_RATE_LIMITS[feature]):
            self.assertTrue(
                check_ai_rate_limit(user_id, feature)
            )

    def test_first_request_allowed(self):
        self.assertTrue(
            check_ai_rate_limit(self.user_id, self.feature)
        )

    def test_all_configured_limits(self):
        for feature, limit in AI_RATE_LIMITS.items():
            with self.subTest(feature=feature):
                for _ in range(limit):
                    self.assertTrue(
                        check_ai_rate_limit(
                            self.user_id, feature
                        )
                    )

                self.assertFalse(
                    check_ai_rate_limit(
                        self.user_id, feature
                    )
                )

    def test_extra_request_blocked(self):
        self.exhaust_limit(self.user_id, self.feature)

        self.assertFalse(
            check_ai_rate_limit(self.user_id, self.feature)
        )

    def test_repeated_excess_requests_blocked(self):
        self.exhaust_limit(self.user_id, self.feature)

        for _ in range(5):
            self.assertFalse(
                check_ai_rate_limit(
                    self.user_id, self.feature
                )
            )

    def test_other_user_unaffected(self):
        self.exhaust_limit(self.user_id, self.feature)

        self.assertTrue(
            check_ai_rate_limit(1002, self.feature)
        )

    def test_other_feature_unaffected(self):
        self.exhaust_limit(self.user_id, self.feature)

        self.assertTrue(
            check_ai_rate_limit(
                self.user_id, "coding_generation"
            )
        )

    def test_unknown_feature_rejected(self):
        with self.assertRaises(ValueError):
            check_ai_rate_limit(
                self.user_id, "unknown_feature"
            )

    def test_invalid_user_ids_rejected(self):
        for user_id in (None, 0, -1, True, "1001", 1.5):
            with self.subTest(user_id=user_id):
                with self.assertRaises(ValueError):
                    check_ai_rate_limit(
                        user_id, self.feature
                    )

    def test_cache_key_is_deterministic(self):
        first = build_ai_rate_limit_key(
            self.user_id, self.feature
        )

        second = build_ai_rate_limit_key(
            self.user_id, self.feature
        )

        self.assertEqual(first, second)

    def test_different_users_have_different_keys(self):
        self.assertNotEqual(
            build_ai_rate_limit_key(1001, self.feature),
            build_ai_rate_limit_key(1002, self.feature),
        )

    def test_different_features_have_different_keys(self):
        self.assertNotEqual(
            build_ai_rate_limit_key(
                self.user_id, "coding_evaluation"
            ),
            build_ai_rate_limit_key(
                self.user_id, "coding_generation"
            ),
        )

    def test_counter_increments_correctly(self):
        key = build_ai_rate_limit_key(
            self.user_id, self.feature
        )

        check_ai_rate_limit(self.user_id, self.feature)
        check_ai_rate_limit(self.user_id, self.feature)

        self.assertEqual(cache.get(key), 2)

    def test_new_window_after_key_removal(self):
        self.exhaust_limit(self.user_id, self.feature)

        key = build_ai_rate_limit_key(
            self.user_id, self.feature
        )

        cache.delete(key)

        self.assertTrue(
            check_ai_rate_limit(self.user_id, self.feature)
        )

        self.assertEqual(cache.get(key), 1)

    @patch("preparation_ab.ai_rate_limiter.cache.add")
    def test_window_timeout(self, mock_add):
        mock_add.return_value = True

        self.assertTrue(
            check_ai_rate_limit(self.user_id, self.feature)
        )

        mock_add.assert_called_once_with(
            build_ai_rate_limit_key(
                self.user_id, self.feature
            ),
            1,
            timeout=AI_RATE_LIMIT_WINDOW_SECONDS,
        )

        self.assertEqual(
            AI_RATE_LIMIT_WINDOW_SECONDS, 3600
        )

    @patch("preparation_ab.ai_rate_limiter.cache.add")
    def test_cache_failure_blocks_request(self, mock_add):
        mock_add.side_effect = ConnectionError(
            "Simulated cache outage"
        )

        with self.assertLogs(
            "preparation_ab.ai_rate_limiter",
            level="ERROR",
        ):
            self.assertFalse(
                check_ai_rate_limit(
                    self.user_id, self.feature
                )
            )

    @patch("preparation_ab.ai_rate_limiter.cache.incr")
    @patch("preparation_ab.ai_rate_limiter.cache.add")
    def test_expired_counter_recreated(
        self, mock_add, mock_incr
    ):
        mock_add.side_effect = [False, True]
        mock_incr.side_effect = ValueError(
            "Counter expired"
        )

        self.assertTrue(
            check_ai_rate_limit(self.user_id, self.feature)
        )

        self.assertEqual(mock_add.call_count, 2)

    @patch("preparation_ab.ai_rate_limiter.cache.incr")
    @patch("preparation_ab.ai_rate_limiter.cache.add")
    def test_increment_failure_blocks_request(
        self, mock_add, mock_incr
    ):
        mock_add.return_value = False
        mock_incr.side_effect = ConnectionError(
            "Simulated cache outage"
        )

        with self.assertLogs(
            "preparation_ab.ai_rate_limiter",
            level="ERROR",
        ):
            self.assertFalse(
                check_ai_rate_limit(
                    self.user_id, self.feature
                )
            )
