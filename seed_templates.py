import os
import django
import json

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pcms_django.settings')
django.setup()

from dashboard.models import ConfigTemplate

templates = [
    {
        'name': 'PostgreSQL Database',
        'group_name': 'DATABASE',
        'description': 'Standard PostgreSQL connection settings',
        'fields_schema': [
            { 'key': 'ENGINE', 'label': 'Engine', 'type': 'string', 'default_value': 'django.db.backends.postgresql', 'sensitive': False },
            { 'key': 'NAME', 'label': 'Database Name', 'type': 'string', 'default_value': '', 'placeholder': 'my_database', 'sensitive': False },
            { 'key': 'USER', 'label': 'User', 'type': 'string', 'default_value': 'postgres', 'sensitive': False },
            { 'key': 'PASSWORD', 'label': 'Password', 'type': 'string', 'default_value': '', 'sensitive': True },
            { 'key': 'HOST', 'label': 'Host', 'type': 'string', 'default_value': 'localhost', 'sensitive': False },
            { 'key': 'PORT', 'label': 'Port', 'type': 'integer', 'default_value': '5432', 'sensitive': False }
        ]
    },
    {
        'name': 'Redis Cache',
        'group_name': 'CACHE',
        'description': 'Redis cache configuration',
        'fields_schema': [
            { 'key': 'BACKEND', 'label': 'Backend', 'type': 'string', 'default_value': 'django_redis.cache.RedisCache', 'sensitive': False },
            { 'key': 'LOCATION', 'label': 'Location URL', 'type': 'string', 'default_value': 'redis://127.0.0.1:6379/1', 'sensitive': False },
            { 'key': 'PASSWORD', 'label': 'Password (Optional)', 'type': 'string', 'default_value': '', 'sensitive': True }
        ]
    },
    {
        'name': 'AWS S3 Storage',
        'group_name': 'STORAGE',
        'description': 'Amazon S3 Bucket configurations',
        'fields_schema': [
            { 'key': 'AWS_ACCESS_KEY_ID', 'label': 'Access Key', 'type': 'string', 'default_value': '', 'sensitive': True },
            { 'key': 'AWS_SECRET_ACCESS_KEY', 'label': 'Secret Key', 'type': 'string', 'default_value': '', 'sensitive': True },
            { 'key': 'AWS_STORAGE_BUCKET_NAME', 'label': 'Bucket Name', 'type': 'string', 'default_value': '', 'sensitive': False },
            { 'key': 'AWS_S3_REGION_NAME', 'label': 'Region', 'type': 'string', 'default_value': 'us-east-1', 'sensitive': False },
        ]
    },
    {
        'name': 'OpenAI / LLM',
        'group_name': 'AI_SERVICES',
        'description': 'OpenAI API credentials and defaults',
        'fields_schema': [
            { 'key': 'OPENAI_API_KEY', 'label': 'API Key', 'type': 'string', 'default_value': '', 'sensitive': True },
            { 'key': 'OPENAI_MODEL', 'label': 'Default Model', 'type': 'string', 'default_value': 'gpt-4-turbo', 'sensitive': False },
            { 'key': 'MAX_TOKENS', 'label': 'Max Tokens', 'type': 'integer', 'default_value': '2000', 'sensitive': False },
            { 'key': 'TEMPERATURE', 'label': 'Temperature', 'type': 'string', 'default_value': '0.7', 'sensitive': False }
        ]
    }
]

for t_data in templates:
    t, created = ConfigTemplate.objects.get_or_create(
        name=t_data['name'],
        defaults={
            'group_name': t_data['group_name'],
            'description': t_data['description'],
            'fields_schema': t_data['fields_schema']
        }
    )
    if created:
        print(f"Created template: {t.name}")
    else:
        print(f"Template already exists: {t.name}")

print("Seeding completed.")
