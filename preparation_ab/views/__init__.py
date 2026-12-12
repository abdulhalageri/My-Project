
"""Public view exports; existing URL imports remain compatible."""

from .authentication import home
from .authentication import login_view
from .authentication import register_view
from .authentication import logout_view

from .dashboard import dashboard_view

from .profile import profile_view
from .profile import profile_edit_view

from .email_verification import send_email_verification_otp
from .email_verification import verify_email_verification_otp

from .password_reset import forgot_password_view
from .password_reset import verify_password_reset_otp_view
from .password_reset import reset_password_view

from .resume_analysis import resume_upload_view
from .resume_analysis import delete_resume
from .resume_analysis import get_mock_analysis

from .assessments import assessment_list_view
from .assessments import _generate_ai_questions
from .assessments import _assessment_feedback
from .assessments import take_assessment_view
from .assessments import assessment_result_view

from .recommendations import recommendation_view

from .mock_interviews import mock_interview_list
from .mock_interviews import mock_interview_session
from .mock_interviews import process_mock_interview
from .mock_interviews import upload_interview_video
from .mock_interviews import mock_interview_result
from .mock_interviews import interview_history
from .mock_interviews import delete_mock_interview
from .mock_interviews import text_to_speech_api
from .mock_interviews import serve_interview_recording

from .coding_tests import coding_test_list
from .coding_tests import coding_test_session
from .coding_tests import _get_boilerplate
from .coding_tests import submit_coding_test
from .coding_tests import coding_test_result
from .coding_tests import coding_test_history
from .coding_tests import generate_ai_coding_problem
from .coding_tests import delete_coding_submission

from .proctoring import proctor_frame
