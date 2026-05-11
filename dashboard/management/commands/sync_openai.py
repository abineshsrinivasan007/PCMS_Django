from django.core.management.base import BaseCommand
from dashboard.services.openai_sync_service import OpenAISyncService

class Command(BaseCommand):
    help = 'Fetches live usage, projects, API keys, and costs from OpenAI Admin API'

    def handle(self, *args, **kwargs):
        self.stdout.write(self.style.NOTICE("Starting comprehensive OpenAI Admin Sync..."))
        try:
            OpenAISyncService.sync_all()
            self.stdout.write(self.style.SUCCESS("OpenAI Admin Sync completed successfully."))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Sync failed: {str(e)}"))
            import traceback
            traceback.print_exc()
