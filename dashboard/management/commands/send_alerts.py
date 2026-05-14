from django.core.management.base import BaseCommand
from dashboard.services.alert_service import run_all_alert_checks

class Command(BaseCommand):
    help = 'Scans all API Keys and sends rotation alerts for milestones (5, 3, 1, 0 days)'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('--- Starting API Alert Scan ---'))
        
        try:
            run_all_alert_checks()
            self.stdout.write(self.style.SUCCESS('--- Alert Scan Completed Successfully ---'))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'Alert Scan Failed: {str(e)}'))
