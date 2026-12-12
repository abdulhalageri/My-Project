"""Server-side coding attempt lifecycle management."""

import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from preparation_ab.models import CodingAttempt, CustomUser


# Allow a short network delay for automatic submission.
SUBMISSION_GRACE_SECONDS = 10


@transaction.atomic
def get_or_create_coding_attempt(user, problem):
    """Resume an existing attempt or create a new timed attempt."""

    # Serialize attempt creation for the same user on PostgreSQL.
    CustomUser.objects.select_for_update().get(pk=user.pk)

    now = timezone.now()

    existing = (
        CodingAttempt.objects.select_for_update()
        .filter(
            user=user,
            problem=problem,
            status__in=['active', 'processing'],
        )
        .first()
    )

    if existing is not None:
        if existing.status == 'processing':
            return existing

        grace_deadline = existing.expires_at + timedelta(
            seconds=SUBMISSION_GRACE_SECONDS
        )

        if now <= grace_deadline:
            return existing

        existing.status = 'expired'
        existing.save(update_fields=['status'])

    duration_minutes = max(
        1,
        min(180, int(problem.time_limit_minutes))
    )

    return CodingAttempt.objects.create(
        user=user,
        problem=problem,
        token=secrets.token_hex(32),
        status='active',
        expires_at=now + timedelta(
            minutes=duration_minutes
        ),
    )


def get_attempt_remaining_seconds(attempt):
    """Calculate remaining time using the server clock."""

    remaining = (
        attempt.expires_at - timezone.now()
    ).total_seconds()

    return max(0, int(remaining))


def get_attempt_total_seconds(attempt):
    """Return the original server-controlled attempt duration."""

    duration = (
        attempt.expires_at - attempt.started_at
    ).total_seconds()

    return max(1, round(duration))


def get_attempt_elapsed_seconds(attempt, now=None):
    """Calculate elapsed time without trusting browser values."""

    if now is None:
        now = timezone.now()

    elapsed = (
        now - attempt.started_at
    ).total_seconds()

    return max(
        0,
        min(
            get_attempt_total_seconds(attempt),
            int(elapsed),
        ),
    )


def is_attempt_expired(attempt, now=None):
    """Check the deadline including network grace time."""

    if now is None:
        now = timezone.now()

    deadline = attempt.expires_at + timedelta(
        seconds=SUBMISSION_GRACE_SECONDS
    )

    return now > deadline


class CodingAttemptError(Exception):
    """Raised when a coding attempt cannot be submitted."""

    def __init__(self, message, code, status=400):
        super().__init__(message)
        self.code = code
        self.status = status


@transaction.atomic
def claim_coding_attempt(user, problem_id, token):
    """Atomically claim an attempt before AI evaluation."""

    CustomUser.objects.select_for_update().get(pk=user.pk)

    attempt = (
        CodingAttempt.objects.select_for_update()
        .filter(
            user=user,
            problem_id=problem_id,
            token=token,
        )
        .first()
    )

    if attempt is None:
        raise CodingAttemptError(
            'Invalid coding attempt.',
            'invalid_attempt',
            404,
        )

    if attempt.status == 'submitted':
        if attempt.submission_id:
            return attempt, False

        raise CodingAttemptError(
            'This attempt has already been submitted.',
            'already_submitted',
            409,
        )

    if attempt.status == 'processing':
        raise CodingAttemptError(
            'Your submission is already being evaluated.',
            'already_processing',
            409,
        )

    now = timezone.now()

    if attempt.status != 'active' or is_attempt_expired(
        attempt, now
    ):
        raise CodingAttemptError(
            'Your coding attempt has expired.',
            'attempt_expired',
            409,
        )

    updated = CodingAttempt.objects.filter(
        pk=attempt.pk,
        status='active',
    ).update(
        status='processing',
        submitted_at=now,
    )

    if updated != 1:
        raise CodingAttemptError(
            'This attempt is no longer available.',
            'attempt_unavailable',
            409,
        )

    attempt.refresh_from_db()

    return attempt, True


@transaction.atomic
def finalize_coding_attempt(attempt_id, submission):
    """Associate a completed evaluation with its claimed attempt."""

    attempt = CodingAttempt.objects.select_for_update().get(
        pk=attempt_id
    )

    if attempt.status != 'processing':
        raise CodingAttemptError(
            'Attempt is not awaiting evaluation.',
            'invalid_attempt_state',
            409,
        )

    if (
        submission.user_id != attempt.user_id
        or submission.problem_id != attempt.problem_id
    ):
        raise CodingAttemptError(
            'Submission does not match the coding attempt.',
            'submission_mismatch',
            409,
        )

    attempt.submission = submission
    attempt.status = 'submitted'

    attempt.save(
        update_fields=['submission', 'status']
    )

    return attempt


# Maximum time allowed for an interrupted evaluation.
PROCESSING_TIMEOUT_SECONDS = 300


@transaction.atomic
def recover_stale_coding_attempts(user, problem):
    """Expire interrupted coding evaluations safely."""

    CustomUser.objects.select_for_update().get(
        pk=user.pk
    )

    cutoff = timezone.now() - timedelta(
        seconds=PROCESSING_TIMEOUT_SECONDS
    )

    return CodingAttempt.objects.filter(
        user=user,
        problem=problem,
        status='processing',
        submitted_at__lte=cutoff,
    ).update(
        status='expired'
    )