import os
import requests
import datetime
import urllib.parse
import json
import django
from decimal import Decimal

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pcms_django.settings')
django.setup()

from dashboard.services.sync_service import _headers

def verify_messages_usage():
    hdrs = _headers()
    # Try to get usage for the last 7 days
    start_dt = (datetime.datetime.now() - datetime.timedelta(days=7))
    start_str = start_dt.strftime('%Y-%m-%dT00:00:00Z')

    url = f'https://api.anthropic.com/v1/organizations/usage_report/messages?starting_at={urllib.parse.quote(start_str)}&bucket_width=1d&group_by[]=model&group_by[]=api_key_id'

    print(f'Fetching: {url}')
    resp = requests.get(url, headers=hdrs, timeout=30)
    print(f'Status: {resp.status_code}')

    if resp.status_code == 200:
        data = resp.json()
        # Print the first bucket and first result to verify schema
        if data.get('data'):
            # Find a bucket with results
            bucket_with_results = None
            for b in data['data']:
                if b.get('results'):
                    bucket_with_results = b
                    break
            
            if not bucket_with_results:
                bucket_with_results = data['data'][0]

            print('\n--- Bucket Schema ---')
            print(f'starting_at: {bucket_with_results.get("starting_at")}')
            print(f'ending_at: {bucket_with_results.get("ending_at")}')
            
            if bucket_with_results.get('results'):
                first_result = bucket_with_results['results'][0]
                print('\n--- Result Schema ---')
                print(json.dumps(first_result, indent=2))
            else:
                print('\nNo results found in any of the returned buckets.')
        else:
            print('\nNo data returned in usage report.')
    else:
        print(f'Error: {resp.text}')

if __name__ == "__main__":
    verify_messages_usage()
