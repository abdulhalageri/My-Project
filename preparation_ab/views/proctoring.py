"""Proctoring views."""
from ._shared import (
    JsonResponse,
    base64,
    binascii,
    csrf_exempt,
    cv2,
    json,
    logger,
    login_required,
    np,
    yolo_model,
)


@csrf_exempt
@login_required(login_url='login')
def proctor_frame(request):
    """Run ONNX object detection while preserving the frontend API contract."""
    ready = yolo_model is not None
    if request.method == 'GET':
        return JsonResponse({
            'status': 'success' if ready else 'error',
            'ready': ready,
        }, status=200 if ready else 503)

    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid method'}, status=405)

    if not ready:
        return JsonResponse({
            'status': 'warning',
            'message': 'AI Proctoring Offline',
            'detections': [],
        }, status=503)

    try:
        data = json.loads(request.body)
        if not isinstance(data, dict):
            raise ValueError('Invalid request body')
        image_data = data.get('image', '')
        if not isinstance(image_data, str) or not image_data:
            raise ValueError('Missing camera frame')
        if len(image_data) > 2_000_000:
            raise ValueError('Camera frame too large')
        header, encoded = image_data.split(';base64,', 1)
        if header not in ('data:image/jpeg', 'data:image/png', 'data:image/webp'):
            raise ValueError('Unsupported camera image format')
        image_bytes = base64.b64decode(encoded, validate=True)
        image = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
        if image is None or image.size == 0:
            raise ValueError('Invalid camera frame')
    except (ValueError, TypeError, binascii.Error, cv2.error):
        return JsonResponse({
            'status': 'error', 'message': 'Invalid camera frame',
        }, status=400)

    try:
        results = yolo_model.detect(image, conf=0.50, iou=0.45)
        detections = [item['label'] for item in results]
        violations = [
            f"Unauthorized object: {label}"
            for label in dict.fromkeys(detections)
            if label in ('cell phone', 'laptop', 'book', 'tablet')
        ]
        person_count = detections.count('person')
        if person_count == 0:
            violations.append('No person detected')
        elif person_count > 1:
            violations.append('PROXY ALERT: Multiple people detected!')

        return JsonResponse({
            'status': 'success',
            'detections': detections,
            'violations': violations,
            'secure': not violations,
        })
    except Exception:
        logger.exception('ONNX camera inference failed')
        return JsonResponse({
            'status': 'error', 'message': 'AI detection failed',
        }, status=500)

