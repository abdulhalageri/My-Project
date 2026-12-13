from django.db import models
from django.core.files.storage import storages


def get_private_media_storage():
    return storages['private_media']

from django.contrib.auth.models import AbstractUser


class CustomUser(AbstractUser):
    ROLE_CHOICES = (
        ('student', 'Student'),
        ('admin', 'Admin'),
    )

    DEPARTMENT_CHOICES = (
        ('CSE', 'Computer Science & Engineering'),
        ('IT', 'Information Technology'),
        ('ISE', 'Information Science & Engineering'),
        ('AI', 'Artificial Intelligence'),
        ('AI_ML', 'Artificial Intelligence & Machine Learning'),
        ('AI_DS', 'AI & Data Science'),
        ('ML', 'Machine Learning'),
        ('DS', 'Data Science'),
        ('CS', 'Cyber Security'),
        ('SE', 'Software Engineering'),
        ('CLOUD', 'Cloud Computing'),
        ('IOT', 'Internet of Things (IoT)'),
        ('COE', 'Computer Engineering'),
        ('CSBS', 'Computer Science & Business Systems'),
        ('CSD', 'Computer Science & Design'),
        ('BIG_DATA', 'Big Data Analytics'),
        ('INFO_SEC', 'Information Security'),
        ('NETWORKING', 'Computer Networking'),
        ('BLOCKCHAIN', 'Blockchain Technology'),
        ('DEVOPS', 'DevOps'),
        ('FULL_STACK', 'Full Stack Development'),
        ('BCA', 'Bachelor of Computer Applications (BCA)'),
        ('MCA', 'Master of Computer Applications (MCA)'),
        ('BSC_CS', 'Computer Science (B.Sc)'),
        ('MSC_CS', 'Computer Science (M.Sc)'),
        ('Other', 'Other IT Department'),
    )

    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        default='student'
    )

    phone = models.CharField(
        max_length=15,
        blank=True,
        null=True
    )

    phone_verified = models.BooleanField(default=False)

    email_verified = models.BooleanField(default=False)

    # Account security state version
    security_version = models.PositiveBigIntegerField(
        default=0,
        editable=False
    )

    department = models.CharField(
        max_length=100,
        choices=DEPARTMENT_CHOICES,
        blank=True,
        null=True
    )

    year_of_passing = models.IntegerField(
        blank=True,
        null=True
    )

    cgpa = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        blank=True,
        null=True
    )

    profile_picture = models.ImageField(
        upload_to='profile_pics/',
        blank=True,
        null=True
    )

    # Student Profile Fields

    bio = models.TextField(
        blank=True,
        null=True
    )

    skills = models.TextField(
        blank=True,
        null=True,
        help_text="Enter skills separated by commas"
    )

    linkedin_url = models.URLField(
        blank=True,
        null=True
    )

    github_url = models.URLField(
        blank=True,
        null=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta(AbstractUser.Meta):
        constraints = [

            # Prevent duplicate verified mobile numbers

            models.UniqueConstraint(
                fields=['phone'],
                condition=models.Q(phone_verified=True),
                name='unique_verified_phone'
            ),

            # Prevent duplicate verified email addresses
            # regardless of uppercase or lowercase

            models.UniqueConstraint(
                models.functions.Lower('email'),
                condition=(
                    models.Q(email_verified=True)
                    & ~models.Q(email='')
                ),
                name='unique_verified_email'
            ),

            # Prevent empty email addresses being verified

            models.CheckConstraint(
                condition=(
                    models.Q(email_verified=False)
                    | ~models.Q(email='')
                ),
                name='verified_email_not_empty'
            ),

        ]

    def __str__(self):
        return f"{self.username} ({self.role})"


class Category(models.Model):
    """Assessment categories like Quantitative Aptitude, Logical Reasoning, etc."""
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)
    time_per_question = models.IntegerField(default=60, help_text="Seconds allowed per question")

    def __str__(self):
        return self.name

    class Meta:
        verbose_name_plural = "Categories"


class Question(models.Model):
    """Multiple choice questions for assessments."""
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='questions')
    text = models.TextField()
    option_a = models.CharField(max_length=255)
    option_b = models.CharField(max_length=255)
    option_c = models.CharField(max_length=255)
    option_d = models.CharField(max_length=255)
    correct_answer = models.CharField(max_length=1, choices=[('A', 'A'), ('B', 'B'), ('C', 'C'), ('D', 'D')])
    explanation = models.TextField(blank=True, default='')
    is_ai_generated = models.BooleanField(default=False)
    generated_for_user = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, blank=True, related_name='generated_questions')

    def __str__(self):
        return f"{self.category.name}: {self.text[:50]}..."


class AssessmentAttempt(models.Model):
    """Result of an assessment attempt by a student."""
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='assessment_attempts')
    category = models.ForeignKey(Category, on_delete=models.CASCADE)
    score = models.IntegerField()
    total_questions = models.IntegerField()
    time_taken_seconds = models.IntegerField(default=0)
    answer_details = models.JSONField(default=list, blank=True)
    ai_feedback = models.TextField(blank=True, default='')
    feedback_source = models.CharField(max_length=20, default='rule_based')
    attempted_questions = models.IntegerField(null=True, blank=True)
    completed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.category.name} ({self.score}/{self.total_questions})"

    class Meta:
        ordering = ['-completed_at']


class Recommendation(models.Model):
    """Personalized career or skill recommendations for a student."""
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='recommendations')
    title = models.CharField(max_length=200)
    content = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Rec for {self.user.username}: {self.title}"


# RESUME UPLOAD

def resume_upload_path(instance, filename):
    """Store each user's resumes in their own subfolder."""
    return f'resumes/user_{instance.user.id}/{filename}'
 
 
class ResumeUpload(models.Model):
    user              = models.ForeignKey(
                            CustomUser,
                            on_delete=models.CASCADE,
                            related_name='resumes'
                        )
    file              = models.FileField(
        upload_to=resume_upload_path,
        storage=get_private_media_storage,
    )
    original_filename = models.CharField(max_length=255)
    uploaded_at       = models.DateTimeField(auto_now_add=True)
 
    # Optional: store parsed analysis score for dashboard display
    overall_score     = models.IntegerField(blank=True, null=True)
    analysis_json     = models.JSONField(blank=True, null=True)
 
    class Meta:
        ordering = ['-uploaded_at']
 
    def __str__(self):
        return f"{self.user.username} — {self.original_filename} ({self.uploaded_at:%Y-%m-%d})"
 
    @property
    def file_extension(self):
        return self.original_filename.rsplit('.', 1)[-1].lower() if '.' in self.original_filename else ''


# MOCK INTERVIEW MODULE

class InterviewQuestion(models.Model):
    ROUND_CHOICES = (
        ('HR', 'HR Round'),
        ('Technical', 'Technical Round'),
    )

    DIFFICULTY_CHOICES = (
        ('Basic', 'Basic'),
        ('Intermediate', 'Intermediate'),
        ('Advanced', 'Advanced'),
    )

    round_type = models.CharField(
        max_length=20,
        choices=ROUND_CHOICES
    )

    text = models.TextField()

    language = models.CharField(
        max_length=50,
        default='General',
        db_index=True
    )

    category = models.CharField(
        max_length=100,
        default='General'
    )

    difficulty = models.CharField(
        max_length=20,
        choices=DIFFICULTY_CHOICES,
        default='Basic'
    )

    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.round_type} | {self.language} | {self.text[:50]}"


class MockInterviewSession(models.Model):
    STATUS_CHOICES = (
        ('Completed', 'Completed'),
        ('Failed', 'Failed (Too many interruptions)'),
        ('In Progress', 'In Progress'),
    )
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='interview_sessions')
    round_type = models.CharField(max_length=20)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='In Progress')
    title = models.CharField(max_length=200, default='Untitled Session')
    user_notes = models.TextField(blank=True, null=True)
    warnings = models.IntegerField(default=0)
    monitoring_mode = models.CharField(
        max_length=20,
        choices=(
            ('unknown', 'Not recorded'),
            ('practice', 'Unproctored practice'),
            ('browser_reported', 'Browser-reported monitoring'),
        ),
        default='unknown',
    )
    feedback = models.TextField(blank=True, null=True)
    score = models.IntegerField(default=0)
    interview_token = models.CharField(
        max_length=32,
        unique=True,
        null=True,
        blank=True,
        editable=False
    )

    # Question-wise Interview Evaluation

    EVALUATION_CHOICES = (
        ('legacy', 'Previous Evaluation'),
        ('pending', 'Evaluation Pending'),
        ('completed', 'Evaluation Completed'),
        ('unavailable', 'Evaluation Unavailable'),
        ('terminated', 'Interview Terminated'),
    )

    language = models.CharField(
        max_length=50,
        default='General'
    )

    evaluation_status = models.CharField(
        max_length=20,
        choices=EVALUATION_CHOICES,
        default='legacy'
    )

    total_questions = models.PositiveIntegerField(default=0)

    attempted_questions = models.PositiveIntegerField(default=0)

    correct_answers = models.PositiveIntegerField(default=0)

    partially_correct_answers = models.PositiveIntegerField(default=0)

    incorrect_answers = models.PositiveIntegerField(default=0)

    unanswered_questions = models.PositiveIntegerField(default=0)

    answer_details = models.JSONField(
        default=list,
        blank=True
    )
    
    # Performance Metrics
    wpm = models.IntegerField(default=0)
    filler_count = models.IntegerField(default=0)
    confidence_score = models.IntegerField(default=0)
    transcript = models.TextField(blank=True, null=True)
    recording = models.FileField(
        upload_to='interview_recordings/',
        storage=get_private_media_storage,
        null=True,
        blank=True,
    )
    strengths = models.TextField(blank=True, null=True)
    weaknesses = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.round_type} ({self.status})"


# ─────────────────────────────────────
# CODING TEST MODULE
# ─────────────────────────────────────

class CodingProblem(models.Model):
    DIFFICULTY_CHOICES = (
        ('Basic', 'Basic'),
        ('Intermediate', 'Intermediate'),
    )
    title = models.CharField(max_length=200)
    description = models.TextField(help_text="Full problem statement with constraints")
    difficulty = models.CharField(max_length=20, choices=DIFFICULTY_CHOICES, default='Basic')
    company_tag = models.CharField(max_length=100, help_text="e.g. Infosys, TCS, Accenture")
    time_limit_minutes = models.IntegerField(default=30)
    sample_input = models.TextField(blank=True)
    sample_output = models.TextField(blank=True)
    test_cases = models.JSONField(default=list, help_text="List of {input, expected_output} objects")
    is_ai_generated = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"[{self.company_tag}] {self.title} ({self.difficulty})"

    class Meta:
        ordering = ['company_tag', 'difficulty', 'title']

class CodingAttempt(models.Model):
    STATUS_CHOICES = (
        ('active', 'Active'),
        ('processing', 'Processing'),
        ('submitted', 'Submitted'),
        ('expired', 'Expired'),
    )

    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='coding_attempts',
    )

    problem = models.ForeignKey(
        CodingProblem,
        on_delete=models.CASCADE,
        related_name='attempts',
    )

    token = models.CharField(
        max_length=64,
        unique=True,
        editable=False,
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='active',
    )

    started_at = models.DateTimeField(
        auto_now_add=True,
    )

    expires_at = models.DateTimeField()

    submitted_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    submission = models.OneToOneField(
        'CodingSubmission',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='coding_attempt',
    )

    class Meta:
        ordering = ['-started_at']

        constraints = [
            models.UniqueConstraint(
                fields=['user', 'problem'],
                condition=models.Q(
                    status__in=['active', 'processing']
                ),
                name='unique_open_coding_attempt',
            ),
        ]

        indexes = [
            models.Index(
                fields=['user', 'status'],
                name='coding_attempt_user_status_idx',
            ),
            models.Index(
                fields=['status', 'expires_at'],
                name='coding_attempt_expiry_idx',
            ),
        ]

    def __str__(self):
        return (
            f'{self.user.username} - '
            f'{self.problem.title} ({self.status})'
        )


class CodingSubmission(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE, related_name='coding_submissions')
    problem = models.ForeignKey(CodingProblem, on_delete=models.CASCADE, related_name='submissions')
    title = models.CharField(max_length=200, default='Untitled Submission')
    user_notes = models.TextField(blank=True, null=True)
    language = models.CharField(max_length=30)
    code = models.TextField()
    score = models.IntegerField(default=0)
    evaluation_status = models.CharField(max_length=20, default='completed')
    test_cases_passed = models.IntegerField(default=0)
    total_test_cases = models.IntegerField(default=0)
    time_taken_seconds = models.IntegerField(default=0)
    ai_feedback = models.TextField(blank=True)
    corrected_code = models.TextField(blank=True, default='')
    strengths = models.JSONField(default=list)
    weaknesses = models.JSONField(default=list)
    improvement_tips = models.JSONField(default=list)
    submitted_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} — {self.problem.title} ({self.language}, {self.score}%)"

    class Meta:
        ordering = ['-submitted_at']


class AssessmentQuestionHistory(models.Model):
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE
    )
    question_ids = models.JSONField(default=list, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'category'],
                name='unique_assessment_question_history'
            )
        ]

class InterviewQuestionHistory(models.Model):
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE
    )

    round_type = models.CharField(max_length=20)

    language = models.CharField(
        max_length=50,
        default='General'
    )

    question_ids = models.JSONField(
        default=list,
        blank=True
    )

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'round_type', 'language'],
                name='unique_interview_question_history'
            )
        ]

    def __str__(self):
        return f"{self.user.username} - {self.round_type} - {self.language}"


class PhoneOTP(models.Model):
    PURPOSE_CHOICES = (
        ('registration', 'Registration'),
        ('password_reset', 'Password Reset'),
    )

    challenge_id = models.CharField(
        max_length=64,
        unique=True,
        editable=False
    )

    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='phone_otps',
        null=True,
        blank=True
    )

    phone = models.CharField(max_length=15)

    purpose = models.CharField(
        max_length=20,
        choices=PURPOSE_CHOICES
    )

    session_key = models.CharField(
        max_length=64,
        blank=True,
        default=''
    )

    otp_hash = models.CharField(max_length=64)

    attempts = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)

    expires_at = models.DateTimeField()

    last_sent_at = models.DateTimeField(auto_now_add=True)

    is_used = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']

        indexes = [
            models.Index(fields=['phone', 'purpose']),
            models.Index(fields=['expires_at']),
        ]

class EmailOTP(models.Model):
    PURPOSE_CHOICES = (
        ('email_verification', 'Email Verification'),
        ('password_reset', 'Password Reset'),
    )

    challenge_id = models.CharField(
        max_length=64,
        unique=True,
        editable=False
    )

    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='email_otps'
    )

    email = models.EmailField(max_length=254)

    purpose = models.CharField(
        max_length=20,
        choices=PURPOSE_CHOICES
    )

    session_key = models.CharField(
        max_length=64,
        blank=True,
        default=''
    )

    otp_hash = models.CharField(max_length=64)

    attempts = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)

    expires_at = models.DateTimeField()

    last_sent_at = models.DateTimeField(auto_now_add=True)

    is_used = models.BooleanField(default=False)

    class Meta:
        ordering = ['-created_at']

        indexes = [
            models.Index(fields=['email', 'purpose']),
            models.Index(fields=['expires_at']),
        ]