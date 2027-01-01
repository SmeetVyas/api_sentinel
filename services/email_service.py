"""
Email Notification Service for API Sentinel.

Dispatches templated, responsive HTML and plain-text emails for:
- Account registration & welcome
- Email verification with secure one-time token links
- Password reset instructions
- Password change confirmation notices
- Health monitor failure alerts
- Test suite regression & failure reports
"""

import logging
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags

logger = logging.getLogger(__name__)


def send_platform_email(
    to_email: str,
    subject: str,
    template_name: str,
    context: dict,
    fail_silently: bool = True
) -> bool:
    """
    Renders an HTML email template and matching text version, then dispatches it via configured backend.
    """
    if not to_email:
        logger.warning("Attempted to send email with empty recipient address.")
        return False

    context['site_name'] = 'API Sentinel'
    context['default_from_email'] = getattr(settings, 'DEFAULT_FROM_EMAIL', 'alerts@apisentinel.dev')

    try:
        html_content = render_to_string(f"emails/{template_name}.html", context)
        # Attempt text template if exists, else strip html
        try:
            text_content = render_to_string(f"emails/{template_name}.txt", context)
        except Exception:
            text_content = strip_tags(html_content)

        msg = EmailMultiAlternatives(
            subject=f"[API Sentinel] {subject}",
            body=text_content,
            from_email=context['default_from_email'],
            to=[to_email],
        )
        msg.attach_alternative(html_content, "text/html")
        msg.send(fail_silently=fail_silently)
        logger.info(f"Dispatched email '{subject}' to {to_email}")
        return True
    except Exception as exc:
        logger.error(f"Failed sending email '{subject}' to {to_email}: {exc}")
        if not fail_silently:
            raise
        return False
