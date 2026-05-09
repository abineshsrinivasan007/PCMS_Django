from django.core.management.base import BaseCommand
from dashboard.services.usage_tracker import SyncUsageService

class Command(BaseCommand):
    help = 'Syncs API usage and cost from OpenAI and Anthropic Admin APIs'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('Starting usage sync...'))
        SyncUsageService.sync_all()
        self.stdout.write(self.style.SUCCESS('Usage sync completed successfully.'))
