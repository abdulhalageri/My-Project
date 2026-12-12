import requests

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend
from email.utils import parseaddr


class BrevoEmailBackend(BaseEmailBackend):
    API_URL = "https://api.brevo.com/v3/smtp/email"

    def send_messages(self, email_messages):
        if not email_messages:
            return 0

        api_key = getattr(settings, "BREVO_API_KEY", "").strip()

        if not api_key:
            if self.fail_silently:
                return 0
            raise RuntimeError("Brevo API key is not configured.")

        sent_count = 0

        for message in email_messages:
            if not message.recipients():
                continue

            try:
                sender_name, sender_email = parseaddr(
                    message.from_email or settings.DEFAULT_FROM_EMAIL
                )

                if not sender_email:
                    raise RuntimeError("Brevo sender is not configured.")

                if message.attachments or message.cc or message.bcc:
                    raise RuntimeError(
                        "Unsupported Brevo email message format."
                    )

                payload = {
                    "sender": {
                        "name": sender_name or "PlacementHub",
                        "email": sender_email,
                    },
                    "to": [
                        {"email": parseaddr(address)[1]}
                        for address in message.to
                    ],
                    "subject": message.subject,
                    "textContent": message.body,
                }

                response = requests.post(
                    self.API_URL,
                    headers={
                        "api-key": api_key,
                        "accept": "application/json",
                        "content-type": "application/json",
                    },
                    json=payload,
                    timeout=15,
                    allow_redirects=False,
                )

                if response.status_code != 201:
                    raise RuntimeError(
                        f"Brevo email delivery rejected "
                        f"(HTTP {response.status_code})."
                    )

                sent_count += 1

            except Exception:
                if not self.fail_silently:
                    raise RuntimeError(
                        "Brevo email delivery failed."
                    ) from None

        return sent_count
