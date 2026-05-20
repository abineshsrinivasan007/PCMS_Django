#!/usr/bin/env bash
# exit on error
set -o errexit

# Install dependencies
pip install -r requirements.txt

# Compile/Collect static files
python manage.py collectstatic --no-input

# Run migrations
python manage.py migrate

# Automatically create a superuser if it doesn't exist
python manage.py shell -c "import os; from django.contrib.auth import get_user_model; User = get_user_model(); User.objects.filter(username='admin').exists() or User.objects.create_superuser('admin', os.getenv('SUPERUSER_EMAIL', 'admin@example.com'), os.getenv('SUPERUSER_PASSWORD', 'adminpassword123'))"
