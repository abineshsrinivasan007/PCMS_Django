import traceback
from django.core.management.base import BaseCommand
from dashboard.services.sync_service import run_full_sync
from dashboard.services.alert_service import run_all_alert_checks


class Command(BaseCommand):
    help = "Sync Anthropic usage data, calculate costs, and run all alert checks."

    def handle(self, *args, **kwargs):
        self.stdout.write(self.style.NOTICE("=" * 60))
        self.stdout.write(self.style.NOTICE("  Anthropic Sync & Alert -- Starting"))
        self.stdout.write(self.style.NOTICE("=" * 60))

        try:
            run_full_sync()
            self.stdout.write(self.style.SUCCESS("[OK] Sync completed."))
        except Exception as exc:
            self.stdout.write(self.style.ERROR(f"[FAIL] Sync failed: {exc}"))
            traceback.print_exc()

        try:
            run_all_alert_checks()
            self.stdout.write(self.style.SUCCESS("[OK] Alert checks completed."))
        except Exception as exc:
            self.stdout.write(self.style.ERROR(f"[FAIL] Alert checks failed: {exc}"))
            traceback.print_exc()

        self.stdout.write(self.style.NOTICE("=" * 60))
        self.stdout.write(self.style.SUCCESS("  Done."))
        self.stdout.write(self.style.NOTICE("=" * 60))
