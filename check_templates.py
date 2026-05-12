import os
import django
from django.template.loader import render_to_string
from django.conf import settings

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pcms_django.settings')
django.setup()

def check_template(name):
    print(f"--- Checking {name} ---")
    try:
        # Mock context
        context = {
            'api_keys': [],
            'cost_by_model': [],
            'daily_trends': [],
            'org_admins': [],
            'team_members': [],
            'cache_hit_rate': 0
        }
        render_to_string(f'dashboard/{name}', context)
        print("SUCCESS: Template rendered without syntax errors.")
    except Exception as e:
        print(f"ERROR: {str(e)}")

check_template('openai_dashboard.html')
check_template('anthropic_dashboard.html')
