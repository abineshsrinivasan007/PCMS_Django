import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pcms_django.settings')
django.setup()

from dashboard.models import AuditLog

def clean_logs():
    logs = AuditLog.objects.filter(detail__contains="Client '")
    count = 0
    for log in logs:
        # Before: Client 'Name' synchronized config for 'Project'
        # After: Sync: 'Project' (Automated)
        log.detail = log.detail.replace("Client '", "Project: '").replace("synchronized config for", "sync:")
        if log.user == "Lumina Datamatrics":
            log.user = "SYNC_API"
        log.save()
        count += 1
    print(f"Updated {count} audit logs.")

if __name__ == "__main__":
    clean_logs()
