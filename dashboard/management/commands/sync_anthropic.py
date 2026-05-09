import sys
import traceback
from django.core.management.base import BaseCommand
from dashboard.services.anthropic_admin import AnthropicAdminSyncService

class Command(BaseCommand):
    help = 'Fetches live usage, keys, workspaces, and users from Anthropic Admin API'

    def handle(self, *args, **kwargs):
        self.stdout.write(self.style.NOTICE("Starting comprehensive Anthropic Admin Sync..."))
        try:
            AnthropicAdminSyncService.sync_all()
            self.stdout.write(self.style.SUCCESS("Anthropic Admin Sync completed successfully."))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Sync failed: {str(e)}"))
            traceback.print_exc()
