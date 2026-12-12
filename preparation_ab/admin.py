
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.db import transaction

from .models import (
    CustomUser,
    Category,
    Question,
    AssessmentAttempt,
    CodingProblem,
    CodingSubmission,
    MockInterviewSession,
    InterviewQuestion,
    EmailOTP,
    PhoneOTP,
)


# ==========================================
# CUSTOM USER ADMIN
# ==========================================

@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):

    list_display = (
        'username',
        'email',
        'email_verified',
        'phone_verified',
        'first_name',
        'last_name',
        'role',
        'department',
        'year_of_passing',
    )

    list_filter = (
        'role',
        'department',
        'year_of_passing',
        'email_verified',
        'phone_verified',
    )

    search_fields = (
        'username',
        'email',
        'first_name',
        'last_name',
    )

    readonly_fields = (
        'email_verified',
        'phone_verified',
        'security_version',
    )

    fieldsets = UserAdmin.fieldsets + (
        ('Placement Info', {
            'fields': (
                'role',
                'phone',
                'department',
                'year_of_passing',
                'cgpa',
                'profile_picture',
                'bio',
                'skills',
                'linkedin_url',
                'github_url',
            )
        }),
        ('Account Security', {
            'fields': (
                'email_verified',
                'phone_verified',
                'security_version',
            )
        }),
    )

    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Placement Info', {
            'fields': (
                'role',
                'phone',
                'department',
                'year_of_passing',
                'cgpa',
            )
        }),
    )

    # ======================================
    # SECURE ADMIN ACCOUNT UPDATES
    # ======================================

    def save_model(self, request, obj, form, change):

        with transaction.atomic():

            # Newly created accounts must not inherit
            # any verified contact status.

            if not change:

                obj.email_verified = False
                obj.phone_verified = False

                super().save_model(
                    request,
                    obj,
                    form,
                    change,
                )

                return

            # Read the latest account state while
            # holding a database row lock.

            previous_user = (
                CustomUser.objects
                .select_for_update()
                .get(pk=obj.pk)
            )

            email_changed = (
                previous_user.email != obj.email
            )

            phone_changed = (
                previous_user.phone != obj.phone
            )

            # Preserve current database-managed values
            # instead of trusting a stale model instance.

            obj.security_version = (
                previous_user.security_version
            )

            obj.email_verified = (
                previous_user.email_verified
            )

            obj.phone_verified = (
                previous_user.phone_verified
            )

            # A new email must be verified separately.

            if email_changed:
                obj.email_verified = False

            # A new phone number must be verified separately.

            if phone_changed:
                obj.phone_verified = False

            # Save account changes.
            # The database trigger automatically updates
            # the security version when required.

            super().save_model(
                request,
                obj,
                form,
                change,
            )

            # Invalidate unused OTPs associated with
            # the previous email address.

            if email_changed:

                EmailOTP.objects.filter(
                    user_id=obj.pk,
                    is_used=False,
                ).update(
                    is_used=True
                )

            # Invalidate unused OTPs associated with
            # the previous phone number.

            if phone_changed:

                PhoneOTP.objects.filter(
                    user_id=obj.pk,
                    is_used=False,
                ).update(
                    is_used=True
                )

            # Reload the database-managed security version.

            obj.refresh_from_db(
                fields=[
                    'security_version',
                    'email_verified',
                    'phone_verified',
                ]
            )


# ==========================================
# CATEGORY ADMIN
# ==========================================

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):

    list_display = (
        'name',
        'time_per_question',
    )


# ==========================================
# QUESTION ADMIN
# ==========================================

@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):

    list_display = (
        'text',
        'category',
        'is_ai_generated',
    )

    list_filter = (
        'category',
        'is_ai_generated',
    )


# ==========================================
# ASSESSMENT ATTEMPT ADMIN
# ==========================================

@admin.register(AssessmentAttempt)
class AssessmentAttemptAdmin(admin.ModelAdmin):

    list_display = (
        'user',
        'category',
        'score',
        'total_questions',
        'completed_at',
    )

    list_filter = (
        'category',
        'completed_at',
    )


# ==========================================
# CODING PROBLEM ADMIN
# ==========================================

@admin.register(CodingProblem)
class CodingProblemAdmin(admin.ModelAdmin):

    list_display = (
        'title',
        'company_tag',
        'difficulty',
        'time_limit_minutes',
    )

    list_filter = (
        'company_tag',
        'difficulty',
    )

    search_fields = (
        'title',
        'description',
    )


# ==========================================
# CODING SUBMISSION ADMIN
# ==========================================

@admin.register(CodingSubmission)
class CodingSubmissionAdmin(admin.ModelAdmin):

    list_display = (
        'user',
        'problem',
        'language',
        'score',
        'submitted_at',
    )

    list_filter = (
        'language',
        'submitted_at',
    )


# ==========================================
# INTERVIEW QUESTION ADMIN
# ==========================================

@admin.register(InterviewQuestion)
class InterviewQuestionAdmin(admin.ModelAdmin):

    list_display = (
        'text',
        'round_type',
    )

    list_filter = (
        'round_type',
    )


# ==========================================
# MOCK INTERVIEW SESSION ADMIN
# ==========================================

@admin.register(MockInterviewSession)
class MockInterviewSessionAdmin(admin.ModelAdmin):

    list_display = (
        'user',
        'round_type',
        'status',
        'score',
        'created_at',
    )

    list_filter = (
        'round_type',
        'status',
        'created_at',
    )
