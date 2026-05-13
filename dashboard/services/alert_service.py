"""
Intelligent alert service.
Runs 5 alert checks and sends Gmail emails for new alerts.
Never fires the same alert_type twice in one day.
"""
import datetime
from decimal import Decimal
from django.utils import timezone
from django.db.models import Sum, Avg
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings


def _already_fired_today(alert_type: str) -> bool:
    """Return True if this alert_type was already fired today."""
    from dashboard.models import UsageAlert
    today = timezone.now().date()
    return UsageAlert.objects.filter(
        alert_type=alert_type,
        created_at__date=today,
    ).exists()


def _save_alert(alert_type, severity, title, message, provider="anthropic"):
    """Persist the alert to the database."""
    from dashboard.models import UsageAlert
    return UsageAlert.objects.create(
        alert_type=alert_type,
        severity=severity,
        title=title,
        message=message,
        provider=provider,
    )


def _send_email_alert(alert_obj, template_name: str, context: dict, recipient: str):
    """Send an HTML email for an alert."""
    try:
        subject = f"[{alert_obj.severity.upper()}] {alert_obj.title}"
        html_body = render_to_string(f"emails/{template_name}", context)
        send_mail(
            subject=subject,
            message=alert_obj.message,
            from_email=settings.EMAIL_HOST_USER,
            recipient_list=[recipient],
            html_message=html_body,
            fail_silently=False,
        )
        alert_obj.email_sent = True
        alert_obj.email_sent_to = recipient
        alert_obj.save(update_fields=["email_sent", "email_sent_to"])
        print(f"  [+] Email sent to {recipient}: {alert_obj.title}")
    except Exception as exc:
        print(f"  [!] Email failed for '{alert_obj.title}': {exc}")


# ─── Alert A: Budget Threshold ────────────────────────────────────────────────

def check_budget_alerts():
    from dashboard.models import ProviderSubscription, AnthropicCostReport

    subscriptions = ProviderSubscription.objects.filter(is_active=True)
    for sub in subscriptions:
        today = timezone.now().date()
        month_start = today.replace(day=1)

        month_cost = AnthropicCostReport.objects.filter(
            period_start__gte=month_start, period_start__lte=today
        ).aggregate(total=Sum("actual_cost"))["total"] or Decimal("0")

        if sub.monthly_budget <= 0:
            continue

        pct = float(month_cost / sub.monthly_budget * 100)

        if pct >= 100 and not _already_fired_today("budget_exceeded"):
            alert = _save_alert(
                "budget_exceeded", "critical",
                f"Budget EXCEEDED — {pct:.1f}% used",
                f"Monthly spend ${month_cost:.2f} has exceeded the ${sub.monthly_budget:.2f} budget.",
            )
            _send_email_alert(alert, "budget_warning.html", {
                "org": "Lumina Datamatics Ltd",
                "percent": pct,
                "spend": month_cost,
                "budget": sub.monthly_budget,
                "severity": "critical",
                "alert_type": "Budget Exceeded",
            }, sub.alert_email)

        elif pct >= sub.critical_threshold_percent and not _already_fired_today("budget_critical"):
            alert = _save_alert(
                "budget_critical", "critical",
                f"Budget Critical — {pct:.1f}% of monthly budget used",
                f"Monthly spend ${month_cost:.2f} has reached {pct:.1f}% of the ${sub.monthly_budget:.2f} budget.",
            )
            _send_email_alert(alert, "budget_warning.html", {
                "org": "Lumina Datamatics Ltd",
                "percent": pct,
                "spend": month_cost,
                "budget": sub.monthly_budget,
                "severity": "critical",
                "alert_type": "Budget Critical",
            }, sub.alert_email)

        elif pct >= sub.warning_threshold_percent and not _already_fired_today("budget_warning"):
            alert = _save_alert(
                "budget_warning", "warning",
                f"Budget Warning — {pct:.1f}% of monthly budget used",
                f"Monthly spend ${month_cost:.2f} has reached {pct:.1f}% of the ${sub.monthly_budget:.2f} budget.",
            )
            _send_email_alert(alert, "budget_warning.html", {
                "org": "Lumina Datamatics Ltd",
                "percent": pct,
                "spend": month_cost,
                "budget": sub.monthly_budget,
                "severity": "warning",
                "alert_type": "Budget Warning",
            }, sub.alert_email)


# ─── Alert B: Renewal Reminders ───────────────────────────────────────────────

def check_renewal_alerts():
    from dashboard.models import ProviderSubscription

    REMIND_DAYS = [7, 3, 1]
    subscriptions = ProviderSubscription.objects.filter(is_active=True)
    for sub in subscriptions:
        days_left = sub.days_until_renewal
        if days_left in REMIND_DAYS:
            if not _already_fired_today("renewal_reminder"):
                alert = _save_alert(
                    "renewal_reminder", "info",
                    f"Subscription renews in {days_left} day{'s' if days_left != 1 else ''}",
                    f"Your Anthropic subscription renews on {sub.renewal_date}. {days_left} day(s) remaining.",
                )
                _send_email_alert(alert, "renewal_reminder.html", {
                    "org": "Lumina Datamatics Ltd",
                    "days_left": days_left,
                    "renewal_date": sub.renewal_date,
                    "provider": sub.get_provider_name_display(),
                }, sub.alert_email)


# ─── Alert C: Usage Spike Detection ──────────────────────────────────────────

def check_usage_spike():
    from dashboard.models import AnthropicCostReport

    today = timezone.now().date()
    yesterday = today - datetime.timedelta(days=1)

    today_cost = AnthropicCostReport.objects.filter(period_start=yesterday).aggregate(
        total=Sum("actual_cost")
    )["total"] or Decimal("0")

    seven_days_ago = today - datetime.timedelta(days=8)
    six_days_ago = today - datetime.timedelta(days=2)

    avg_cost = AnthropicCostReport.objects.filter(
        period_start__gte=seven_days_ago, period_start__lte=six_days_ago
    ).values("period_start").annotate(day_total=Sum("actual_cost")).aggregate(
        rolling_avg=Avg("day_total")
    )["rolling_avg"] or Decimal("0")

    if avg_cost > 0 and today_cost > avg_cost * Decimal("3"):
        if not _already_fired_today("usage_spike"):
            alert = _save_alert(
                "usage_spike", "critical",
                f"Usage spike detected — ${today_cost:.4f} vs ${avg_cost:.4f} 7-day avg",
                f"Yesterday's cost (${today_cost:.4f}) is more than 3x the 7-day rolling average (${avg_cost:.4f}).",
            )
            from dashboard.models import ProviderSubscription
            sub = ProviderSubscription.objects.filter(provider_name="anthropic", is_active=True).first()
            if sub:
                _send_email_alert(alert, "usage_spike.html", {
                    "org": "Lumina Datamatics Ltd",
                    "today_cost": today_cost,
                    "avg_cost": avg_cost,
                    "multiplier": float(today_cost / avg_cost) if avg_cost else 0,
                    "date": yesterday,
                }, sub.alert_email)


# ─── Alert D: Expensive Opus Model ───────────────────────────────────────────

def check_opus_usage():
    from dashboard.models import AnthropicCostReport

    today = timezone.now().date()
    month_start = today.replace(day=1)

    opus_tokens = AnthropicCostReport.objects.filter(
        period_start__gte=month_start,
        model__icontains="opus",
    ).aggregate(total_in=Sum("input_tokens"))["total_in"] or 0

    OPUS_THRESHOLD = 100_000
    if opus_tokens > OPUS_THRESHOLD and not _already_fired_today("opus_heavy_usage"):
        alert = _save_alert(
            "opus_heavy_usage", "warning",
            f"Heavy Claude Opus usage — {opus_tokens:,} input tokens this month",
            f"Claude Opus input token usage ({opus_tokens:,}) has exceeded {OPUS_THRESHOLD:,} this month. Opus is the most expensive model.",
        )
        from dashboard.models import ProviderSubscription
        sub = ProviderSubscription.objects.filter(provider_name="anthropic", is_active=True).first()
        if sub:
            _send_email_alert(alert, "opus_alert.html", {
                "org": "Lumina Datamatics Ltd",
                "opus_tokens": opus_tokens,
                "threshold": OPUS_THRESHOLD,
            }, sub.alert_email)


# ─── Alert E: API Key Abuse ────────────────────────────────────────────────────

def check_key_abuse():
    from dashboard.models import ApiKeyCostSummary

    today = timezone.now().date()
    current_month = today.strftime("%Y-%m")

    summaries = list(
        ApiKeyCostSummary.objects.filter(year_month=current_month)
        .exclude(total_cost=0)
        .values("api_key_name", "total_cost")
    )

    if len(summaries) < 2:
        return

    costs = [float(s["total_cost"]) for s in summaries]
    avg_cost = sum(costs) / len(costs)
    ABUSE_MULTIPLIER = 5

    for s in summaries:
        if float(s["total_cost"]) > avg_cost * ABUSE_MULTIPLIER:
            if not _already_fired_today("key_abuse"):
                alert = _save_alert(
                    "key_abuse", "critical",
                    f"API key abuse detected — '{s['api_key_name']}' cost ${s['total_cost']:.4f}",
                    f"API key '{s['api_key_name']}' spent ${s['total_cost']:.4f} this month — over {ABUSE_MULTIPLIER}x the average key cost of ${avg_cost:.4f}.",
                )
                from dashboard.models import ProviderSubscription
                sub = ProviderSubscription.objects.filter(
                    provider_name="anthropic", is_active=True
                ).first()
                if sub:
                    _send_email_alert(alert, "key_abuse.html", {
                        "org": "Lumina Datamatics Ltd",
                        "key_name": s["api_key_name"],
                        "key_cost": s["total_cost"],
                        "avg_cost": avg_cost,
                        "multiplier": ABUSE_MULTIPLIER,
                    }, sub.alert_email)


# ─── Alert F: Key Rotation Due ──────────────────────────────────────────────────

def check_rotation_alerts():
    from dashboard.models import ApiKey
    from django.utils import timezone
    import datetime

    # Find keys with rotation policies that are warning or overdue
    keys = ApiKey.objects.filter(rotation_duration_days__isnull=False)
    
    for key in keys:
        status = key.rotation_compliance_status
        if status in ['warning', 'overdue']:
            # Prevent spam: Only send if not sent in the last 3 days
            now = timezone.now()
            if key.last_rotation_alert_sent_at:
                if now < key.last_rotation_alert_sent_at + datetime.timedelta(days=3):
                    continue

            # Determine recipient
            recipient = key.alert_email
            if not recipient:
                # Fallback to a default if possible, or skip
                continue

            severity = 'critical' if status == 'overdue' else 'warning'
            days_left = key.rotation_display_text # e.g. "5 days left" or "Overdue by 2 days"
            
            alert = _save_alert(
                "key_rotation_due", severity,
                f"Key Rotation Required — {key.key_name} ({key.service})",
                f"API Key '{key.key_name}' for {key.service} is {status.upper()}. {days_left}.",
                provider=key.service.lower()
            )

            _send_email_alert(alert, "key_rotation_due.html", {
                "org": "Lumina Datamatics Ltd",
                "key_name": key.key_name,
                "service": key.service,
                "status": status.upper(),
                "days_left_text": days_left,
                "next_rotation": key.next_rotation_date,
            }, recipient)

            # Update the key to record the alert
            key.last_rotation_alert_sent_at = now
            key.save(update_fields=['last_rotation_alert_sent_at'])


# ─── Run All Checks ────────────────────────────────────────────────────────────

def run_all_alert_checks():
    print("[*] Running alert checks...")
    check_budget_alerts()
    check_renewal_alerts()
    check_usage_spike()
    check_opus_usage()
    check_key_abuse()
    check_rotation_alerts()
    print("[*] Alert checks complete.")
