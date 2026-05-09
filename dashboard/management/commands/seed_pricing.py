from django.core.management.base import BaseCommand
from dashboard.services.cost_service import seed_model_pricing


class Command(BaseCommand):
    help = "Seed ModelPricing table with real Anthropic published rates (May 2026)."

    def handle(self, *args, **kwargs):
        seed_model_pricing()
        self.stdout.write(self.style.SUCCESS("[✓] ModelPricing table seeded."))
