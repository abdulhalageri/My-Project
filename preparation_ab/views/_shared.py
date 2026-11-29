import traceback
import binascii
import logging
from ..models import AssessmentQuestionHistory
from pathlib import Path
from django.conf import settings
from django.db.models import Q
from django.http import Http404
import time
from ranged_response import RangedFileResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from ..models import (
    CustomUser, ResumeUpload, Category, Question, AssessmentAttempt, Recommendation,
    InterviewQuestion, MockInterviewSession, CodingProblem, CodingSubmission
)
from ..forms import (
    RegisterForm, LoginForm, ProfileUpdateForm, AssessmentForm,
    MockInterviewUpdateForm, CodingSubmissionUpdateForm
)


import json
import random
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse
from google import genai
from pypdf import PdfReader
import docx
import os
import subprocess
from dotenv import load_dotenv
load_dotenv()
import base64
from io import BytesIO
try:
    import openai
    _openai_available = True
except ImportError:
    openai = None
    _openai_available = False
    print("WARNING: openai not installed.")

# Optional heavy dependencies — server starts fine without them
try:
    import cv2
except ImportError:
    cv2 = None
    print("WARNING: cv2 not installed. Camera features disabled.")

try:
    import numpy as np
except ImportError:
    np = None
    print("WARNING: numpy not installed.")

logger = logging.getLogger("preparation_ab.views")

try:
    from gtts import gTTS
except ImportError:
    gTTS = None
    print("WARNING: gtts not installed. gTTS disabled.")

# Initialize OpenAI Client only when an API key is available
openai_api_key = os.getenv("OPENAI_API_KEY")

if _openai_available and openai_api_key:
    openai_client = openai.OpenAI(api_key=openai_api_key)
else:
    openai_client = None

# Initialize Gemini Client

gemini_api_key = os.getenv("GEMINI_API_KEY")
gemini_client = genai.Client(api_key=gemini_api_key) if gemini_api_key else None


# Model definitions
GEMINI_MODEL_PRO = 'gemini-2.5-flash'
GEMINI_MODEL_FLASH = 'gemini-2.5-flash'

# Load the exported YOLOv8 model using OpenCV DNN, without PyTorch.
# Keep the existing variable name for compatibility with readiness checks.
yolo_model = None
if cv2 is not None and np is not None:
    try:
        from ..onnx_detector import ONNXDetector

        model_path = Path(settings.BASE_DIR) / "ai_models" / "yolov8n.onnx"
        yolo_model = ONNXDetector(model_path)
        logger.info("ONNX proctoring model ready")
    except Exception:
        logger.exception("ONNX proctoring model could not be loaded")


