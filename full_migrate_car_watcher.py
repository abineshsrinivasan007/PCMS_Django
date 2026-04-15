import os
import django
import sys

# Setup Django Environment
sys.path.insert(0, 'D:\\abinesh\\pcms_django')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'pcms_django.settings')
django.setup()

from dashboard.models import Project, Version, Config, ApiKey, Client

def full_migrate_car_watcher():
    # 1. Ensure Project and Version exist
    p, _ = Project.objects.get_or_create(slug='car-watcher', defaults={'name': 'Car Watcher'})
    v, _ = Version.objects.get_or_create(project=p, label='v1.0', defaults={'status': 'active'})
    
    # 2. Add Configs (Non-Secret things)
    configs = {
        'SEARCH_URL': 'http://vtw.elsevier.com/search?query=(title:"$$$" OR issn:"###") AND type:1.6',
        'FTP_HOST': 'sftp-opsbank2.elsevier.com',
        'FTP_PORT': '22',
        'FTP_DIR': '/orders/CreateCLAIP',
        'FTP_SIGNAL_DIR': '/signals/CreateCLAIP',
        'stage': 'final',
        'OUTPUT_DIR': '/efs/s200watcher/output',
        'ERROR_DIR': '/efs/s200watcher/error',
        'DroZone': '/efs/opsbankII/s200'
    }
    
    for key, value in configs.items():
        Config.objects.update_or_create(version=v, key=key, defaults={'value': value})
        
    # 3. Add API Keys (The Secrets!)
    secrets = {
        'DB_HOST': '172.18.254.229',
        'DB_NAME': 'elsevier_car_prod',
        'DB_USER': 'else_prod',
        'DB_PASS': 'D$g#@a^*kH12MD',
        'FTP_USER': 'lumina',
        'FTP_PASS': '0w1M4C5Iq9@RmDE3',
        'username': 'lumina-carii',
        'password': 'Lumina@2025',
        'supplier_code': '187660'
    }
    
    for key, value in secrets.items():
        ApiKey.objects.update_or_create(version=v, key_name=key, defaults={'key_value': value})

    # 4. Connect the Client (ABC Groups)
    client = Client.objects.get(token='cli_036a291993a8472796fedddba3fa9979')
    p.clients.add(client)

    print("✅ FULL MIGRATION COMPLETE: All DB, FTP, and Secret settings for Car Watcher are now in ConfigHub!")

if __name__ == "__main__":
    full_migrate_car_watcher()
