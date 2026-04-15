from django.core.management.base import BaseCommand
from dashboard.models import Project, Version, ApiKey, Config, Client, AuditLog
from django.utils import timezone
import uuid

class Command(BaseCommand):
    help = 'Seed the database with dummy data'

    def handle(self, *args, **options):
        # Clear existing data
        Project.objects.all().delete()
        Client.objects.all().delete()
        AuditLog.objects.all().delete()

        # Create Projects
        projects_data = [
            { 'name': 'Legal Authflow', 'slug': 'legal-authflow', 'description': 'Legal authentication and document processing', 'status': 'active' },
            { 'name': 'Stage Controller', 'slug': 'stage-controller', 'description': 'Automated email delivery service', 'status': 'active' },
            { 'name': 'ConfigHub Central', 'slug': 'config-hub-central', 'description': 'Centralized configurations management', 'status': 'beta' },
            { 'name': 'S3 Storage API', 'slug': 's3-storage-api', 'description': 'Direct S3 upload handling', 'status': 'deprecated' },
        ]

        for p_data in projects_data:
            p = Project.objects.create(**p_data)
            
            # Add a version for each project
            v = Version.objects.create(
                project=p,
                label='v1.0',
                status='active',
                release_notes='Initial production release'
            )

            if p.slug == 'legal-authflow':
                v2 = Version.objects.create(
                    project=p,
                    label='v2.0-beta',
                    status='beta',
                    release_notes='Added Stripe integration'
                )
                # API Keys for v2
                ApiKey.objects.create(
                    version=v2, service='Stripe', key_name='STRIPE_SECRET_KEY',
                    masked_value='sk_live_••••••••••••eA4f', environment='production',
                    status='active', plan='paid', client_name='Acme Corp', limit='500 req/min'
                )
                ApiKey.objects.create(
                    version=v2, service='SendGrid', key_name='SENDGRID_API_KEY',
                    masked_value='SG.••••••••••••••••7x9k', environment='production',
                    status='active', plan='free', client_name='Internal', limit='Unlimited'
                )
                # Configs for v2
                Config.objects.create(version=v2, key='MAX_RETRIES', value='5', type='integer')
                Config.objects.create(version=v2, key='SESSION_TIMEOUT', value='3600', type='integer')

        # Clients
        clients_data = [
            { 'name': 'Lumina Datamatrics', 'email': 'admin@lumina.com', 'phone': '+1 415-555-0172', 'status': 'active', 'requests_used': 1240, 'request_limit': 5000 },
            { 'name': 'Datamatrics Inc', 'email': 'it@datamatrics.io', 'phone': '+1 628-555-0194', 'status': 'active', 'requests_used': 3450, 'request_limit': 10000 },
            { 'name': 'Client 001', 'email': 'dev@client1.com', 'phone': '+44 20-7946-0301', 'status': 'suspended', 'requests_used': 5000, 'request_limit': 5000 },
            { 'name': 'Blue Chip Devs', 'email': 'ops@bluechip.com', 'phone': '+91 98765-43210', 'status': 'active', 'requests_used': 450, 'request_limit': 25000 },
        ]

        for c_data in clients_data:
            Client.objects.create(**c_data)

        # Audit Logs
        AuditLog.objects.create(action='update', entity='API Key', detail='Modified STRIPE_SECRET_KEY on Legal Authflow v2', user='Sarah K.', severity='warning')
        AuditLog.objects.create(action='create', entity='Client', detail='New client: Lumina Datamatrics', user='John M.', severity='info')
        AuditLog.objects.create(action='suspend', entity='Client', detail='Client 001 reached request limit', user='System', severity='danger')
        AuditLog.objects.create(action='create', entity='Version', detail='Legal Authflow v2.0-beta created', user='Sarah K.', severity='success')

        self.stdout.write(self.style.SUCCESS('Successfully seeded database with realistic dummy data!'))
