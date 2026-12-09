
"""Initialize HR and language-specific interview question banks."""

from importlib import import_module
from pkgutil import iter_modules

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from preparation_ab.models import InterviewQuestion
from preparation_ab import question_bank
from preparation_ab.question_bank.hr import HR_QUESTIONS
from preparation_ab.question_bank.fundamentals import FUNDAMENTAL_QUESTIONS


class Command(BaseCommand):
    help = "Seed all HR and Technical interview question banks efficiently"

    @transaction.atomic
    def handle(self, *args, **options):
        question_data = {}

        def collect_questions(round_type, language, questions):
            count = 0

            for category, question_list in questions.items():
                for text in question_list:
                    text = text.strip()

                    if not text:
                        continue

                    key = (round_type, language, text)

                    if key in question_data:
                        raise CommandError(
                            f"Duplicate question in {language}: {text}"
                        )

                    question_data[key] = category
                    count += 1

            self.stdout.write(
                f"{round_type} | {language}: {count} questions"
            )

        # Collect HR questions
        collect_questions("HR", "General", HR_QUESTIONS)

        # Collect common technical questions
        collect_questions(
            "Technical",
            "General",
            FUNDAMENTAL_QUESTIONS,
        )

        # Load language-specific question banks
        for module_info in sorted(
            iter_modules(question_bank.__path__),
            key=lambda item: item.name,
        ):
            if module_info.name in {"hr", "fundamentals"}:
                continue

            module = import_module(
                f"preparation_ab.question_bank.{module_info.name}"
            )

            if not hasattr(module, "LANGUAGE"):
                continue

            if not hasattr(module, "QUESTIONS"):
                continue

            collect_questions(
                "Technical",
                module.LANGUAGE,
                module.QUESTIONS,
            )

        if len(question_data) != 3900:
            raise CommandError(
                f"Expected 3900 questions, found {len(question_data)}."
            )

        self.stdout.write("Loading existing database questions...")

        existing_questions = {}

        for question in InterviewQuestion.objects.all():
            key = (
                question.round_type,
                question.language,
                question.text,
            )

            if key in existing_questions:
                raise CommandError(
                    "Duplicate existing questions found. "
                    "No changes applied."
                )

            existing_questions[key] = question

        new_questions = []
        updated_questions = []

        for key, category in question_data.items():
            round_type, language, text = key

            if key in existing_questions:
                question = existing_questions[key]
                question.category = category
                question.difficulty = "Basic"
                question.is_active = True

                updated_questions.append(question)

            else:
                new_questions.append(
                    InterviewQuestion(
                        round_type=round_type,
                        language=language,
                        text=text,
                        category=category,
                        difficulty="Basic",
                        is_active=True,
                    )
                )

        # Preserve old questions but deactivate them
        InterviewQuestion.objects.update(is_active=False)

        # Insert new questions in batches
        if new_questions:
            self.stdout.write("Creating new questions...")

            InterviewQuestion.objects.bulk_create(
                new_questions,
                batch_size=500,
            )

        # Update existing questions in batches
        if updated_questions:
            self.stdout.write("Updating existing questions...")

            InterviewQuestion.objects.bulk_update(
                updated_questions,
                ["category", "difficulty", "is_active"],
                batch_size=500,
            )

        active_count = InterviewQuestion.objects.filter(
            is_active=True
        ).count()

        if active_count != len(question_data):
            raise CommandError(
                f"Unexpected active question count: {active_count}"
            )

        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS("QUESTION BANK SETUP COMPLETE")
        )
        self.stdout.write(
            f"Total questions processed: {len(question_data)}"
        )
        self.stdout.write(
            f"New questions created: {len(new_questions)}"
        )
        self.stdout.write(
            f"Existing questions updated: {len(updated_questions)}"
        )
        self.stdout.write(f"Active questions: {active_count}")
