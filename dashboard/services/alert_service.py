import os
from decimal import Decimal
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.utils import timezone
import datetime
from dashboard.models import UsageAlert, ApiKey

def _save_alert(alert_type, severity, title, message, provider=None):
    """Internal helper to log alerts in the database."""
    return UsageAlert.objects.create(
        alert_type=alert_type,
        severity=severity,
        title=title,
        message=message,
        provider=provider
    )

def _send_email_alert(alert_obj, template_name, context, recipient_email):
    """Internal helper to render and send HTML emails via SMTP."""
    if not recipient_email:
        print(f" [!] No recipient email for alert {alert_obj.id}. Skipping.")
        return False

    try:
        # Support multiple emails separated by comma
        recipients = [email.strip() for email in recipient_email.split(",") if email.strip()]
        
        if not recipients:
            return False

        html_content = render_to_string(f"emails/{template_name}", context)
        text_content = strip_tags(html_content)

        email = EmailMultiAlternatives(
            subject=alert_obj.title,
            body=text_content,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=recipients,
        )
        email.attach_alternative(html_content, "text/html")
        email.send()
        
        alert_obj.email_sent = True
        alert_obj.email_sent_to = recipient_email
        alert_obj.save()
        print(f"  [+] Email sent to {recipient_email}: {alert_obj.title}")
        return True
    except Exception as e:
        print(f"  [!] Failed to send email alert: {e}")
        return False

# ─── Alert: Key Rotation Due ──────────────────────────────────────────────────

def check_rotation_alerts():
    """
    Main Logic for API Key Rotation Policy.
    Triggers alerts at 5, 3, 1, and 0 days before the deadline.
    """
    # Find keys with rotation policies
    keys = ApiKey.objects.filter(rotation_duration_days__isnull=False)
    
    for key in keys:
        # Calculate days remaining
        if not key.last_rotated_at:
            continue
            
        next_due = key.last_rotated_at.date() + datetime.timedelta(days=key.rotation_duration_days)
        days_until = (next_due - timezone.now().date()).days
        
        # Thresholds: 5, 3, 1, 0 or Overdue
        is_milestone = days_until in [5, 3, 2, 1, 0]
        is_overdue = days_until < 0
        
        if is_milestone or is_overdue:
            # Prevent spam: 1-day cooldown
            now = timezone.now()
            if key.last_rotation_alert_sent_at:
                if now < key.last_rotation_alert_sent_at + datetime.timedelta(days=1):
                    continue

            # Determine recipient
            recipient = key.alert_email
            if not recipient:
                continue

            status = "CRITICAL" if is_overdue else "WARNING"
            
            # Context labels for professional UI
            if is_overdue:
                days_left_text = f"OVERDUE BY {abs(days_until)} DAYS"
                title = f"[CRITICAL] Key Rotation Required — {key.key_name} ({key.service})"
                date_label = "Rotation was due on"
            elif days_until == 0:
                days_left_text = "DUE TODAY"
                title = f"[ACTION REQUIRED] Key Rotation Due Today — {key.key_name}"
                date_label = "Next rotation due"
            else:
                days_left_text = f"DUE IN {days_until} DAYS"
                title = f"[REMINDER] Key Rotation Due Soon — {key.key_name}"
                date_label = "Next rotation due"
            
            alert = _save_alert(
                "key_rotation_due", "critical" if is_overdue else "warning",
                title,
                f"API Key '{key.key_name}' for {key.service} is {status}. {days_left_text}.",
                provider=key.service.lower()
            )

            _send_email_alert(alert, "key_rotation_due.html", {
                "org": "Lumina Datamatics Ltd",
                "key_name": key.key_name,
                "service": key.service,
                "status": status,
                "days_left_text": days_left_text,
                "next_rotation": next_due,
                "date_label": date_label,
                "projects": [p.name for p in key.projects.all()],
                "dashboard_url": "http://localhost:8001/api-keys/", 
            }, recipient)

            # Update the key to record the alert
            key.last_rotation_alert_sent_at = now
            key.save(update_fields=['last_rotation_alert_sent_at'])

# ─── Run All Checks ────────────────────────────────────────────────────────────

def run_all_alert_checks():
    """Entry point for the management command."""
    print("[*] Running rotation alert checks...")
    check_rotation_alerts()
    print("[*] Alert checks complete.")
