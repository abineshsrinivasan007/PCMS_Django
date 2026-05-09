import os
import django

# Setup Django Environment
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pcms_django.settings')
django.setup()

from dashboard.models import ConfigTemplate

def create_templates():
    print("="*100)
    print("CREATING CONFIGURATION TEMPLATES")
    print("="*100)

    templates = [
        {
            "name": "PostgreSQL Database (Standard)",
            "group_name": "DATABASE",
            "description": "Standard configuration for a PostgreSQL database connection.",
            "fields_schema": [
                {"key": "DB_ENGINE", "label": "Database Engine", "type": "string", "default_value": "django.db.backends.postgresql", "sensitive": False},
                {"key": "DB_NAME", "label": "Database Name", "type": "string", "default_value": "pcms_db", "sensitive": False},
                {"key": "DB_USER", "label": "Username", "type": "string", "default_value": "postgres", "sensitive": False},
                {"key": "DB_PASSWORD", "label": "Password", "type": "string", "default_value": "Welcome123", "sensitive": True},
                {"key": "DB_HOST", "label": "Host Address", "type": "string", "default_value": "172.18.208.149", "sensitive": False},
                {"key": "DB_PORT", "label": "Port", "type": "string", "default_value": "5432", "sensitive": False},
            ]
        },
        {
            "name": "Redis Cache Server",
            "group_name": "CACHE",
            "description": "Configuration for Redis caching or message broker.",
            "fields_schema": [
                {"key": "REDIS_HOST", "label": "Redis Host", "type": "string", "default_value": "127.0.0.1", "sensitive": False},
                {"key": "REDIS_PORT", "label": "Redis Port", "type": "string", "default_value": "6379", "sensitive": False},
                {"key": "REDIS_DB", "label": "Database Index", "type": "string", "default_value": "0", "sensitive": False},
                {"key": "REDIS_PASSWORD", "label": "Redis Password", "type": "string", "default_value": "", "sensitive": True},
            ]
        },
        {
            "name": "AWS S3 Storage",
            "group_name": "STORAGE",
            "description": "Configuration for Amazon S3 file storage integration.",
            "fields_schema": [
                {"key": "AWS_ACCESS_KEY_ID", "label": "Access Key ID", "type": "string", "default_value": "", "sensitive": True},
                {"key": "AWS_SECRET_ACCESS_KEY", "label": "Secret Access Key", "type": "string", "default_value": "", "sensitive": True},
                {"key": "AWS_STORAGE_BUCKET_NAME", "label": "S3 Bucket Name", "type": "string", "default_value": "", "sensitive": False},
                {"key": "AWS_S3_REGION_NAME", "label": "Region", "type": "string", "default_value": "us-east-1", "sensitive": False},
            ]
        },
        {
            "name": "SMTP Email Server (Gmail)",
            "group_name": "EMAIL",
            "description": "Configuration for sending emails via Gmail SMTP.",
            "fields_schema": [
                {"key": "EMAIL_HOST", "label": "SMTP Host", "type": "string", "default_value": "smtp.gmail.com", "sensitive": False},
                {"key": "EMAIL_PORT", "label": "SMTP Port", "type": "string", "default_value": "587", "sensitive": False},
                {"key": "EMAIL_USE_TLS", "label": "Use TLS", "type": "boolean", "default_value": "True", "sensitive": False},
                {"key": "EMAIL_HOST_USER", "label": "Sender Email Address", "type": "string", "default_value": "", "sensitive": False},
                {"key": "EMAIL_HOST_PASSWORD", "label": "App Password", "type": "string", "default_value": "", "sensitive": True},
            ]
        }
    ]

    for t_data in templates:
        template, created = ConfigTemplate.objects.update_or_create(
            name=t_data["name"],
            defaults={
                "group_name": t_data["group_name"],
                "description": t_data["description"],
                "fields_schema": t_data["fields_schema"]
            }
        )
        if created:
            print(f"[+] Created Template: {template.name}")
        else:
            print(f"[*] Updated Template: {template.name}")

    print("="*100)
    print("TEMPLATE CREATION COMPLETE")
    print("="*100)

if __name__ == "__main__":
    create_templates()
