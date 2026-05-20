#!/usr/bin/env bash
# exit on error
set -o errexit

# Install dependencies
pip install -r requirements.txt

# Compile/Collect static files
python manage.py collectstatic --no-input

# Run migrations
python manage.py migrate

# Automatically create or update the superuser to match the Render environment variables
python manage.py shell -c "import os; from django.contrib.auth import get_user_model; User = get_user_model(); u, created = User.objects.get_or_create(username='admin', defaults={'email': os.getenv('SUPERUSER_EMAIL', 'admin@example.com')}); u.set_password(os.getenv('SUPERUSER_PASSWORD', 'adminpassword123')); u.is_superuser = True; u.is_staff = True; u.save()"
