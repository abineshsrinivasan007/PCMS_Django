from django.core.management.base import BaseCommand
from dashboard.services.sync_service import run_full_sync

class Command(BaseCommand):
    help = 'Fetches live usage, keys, workspaces, cost reports, and rate limits from Anthropic Admin API'

    def handle(self, *args, **kwargs):
        self.stdout.write(self.style.NOTICE("Starting comprehensive Anthropic Admin Sync..."))
        try:
            run_full_sync()
            self.stdout.write(self.style.SUCCESS("Anthropic Admin Sync completed successfully."))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Sync failed: {str(e)}"))
            import traceback
            traceback.print_exc()
