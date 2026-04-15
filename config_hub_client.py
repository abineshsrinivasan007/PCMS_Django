import requests # pip install requests
import json

class ConfigHubClient:
    """
    Example Client to fetch configurations and API keys from ConfigHub.
    """
    def __init__(self, base_url, token, project_slug):
        self.api_url = f"{base_url.rstrip('/')}/api/v1/config/"
        self.token = token
        self.project_slug = project_slug
        self.configs = {}
        self.api_keys = {}

    def sync(self, version=None):
        """
        Fetches the latest data from the dashboard.
        """
        params = {
            "token": self.token,
            "project": self.project_slug
        }
        if version:
            params["version"] = version

        try:
            print(f"[*] Syncing with ConfigHub: {self.api_url}...")
            response = requests.get(self.api_url, params=params, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            self.configs = data.get('configurations', {})
            self.api_keys = data.get('api_keys', {})
            
            print(f"[+] Sync Successful: {data['project']} ({data['version']})")
            return data
        except Exception as e:
            print(f"[!] Sync Failed: {e}")
            return None

if __name__ == "__main__":
    # --- CONFIGURATION (Replace with your actual keys) ---
    HUB_URL = "http://127.0.0.1:8000"
    MY_TOKEN = "5e023e43-00d2-4501-80de-ee0bd8bf14a4"
    MY_PROJECT = "legal-authflow-final"

    hub = ConfigHubClient(HUB_URL, MY_TOKEN, MY_PROJECT)
    
    # 1. Start Sync
    data = hub.sync()
    
    if data:
        # 2. Accessing 'CONFIG' section (Non-sensitive or toggled masking)
        # You would add 'DATABASE_HOST' and 'DATABASE_PORT' in the Config section
        db_host = hub.configs.get('DATABASE_HOST', 'localhost')
        db_port = hub.configs.get('DATABASE_PORT', '5432')  # Port is a standard config
        
        # 3. Accessing 'API KEY' section (Sensitive by default)
        # These are stored in the API Keys tab
        sendgrid_key = hub.api_keys.get('SENDGRID_API_KEY')
        
        print("\n--- APPLICATION SETTINGS ---")
        print(f"DATABASE: {db_host}:{db_port}")
        
        if sendgrid_key:
            print(f"MAIL SERVER: Connected (Key: {sendgrid_key[:5]}...)")
        else:
            print("MAIL SERVER: Not Configured")
            
        print(f"ENVIRONMENT: {data['environment']}")
        print(f"LAST SYNC: {data['synced_at']}")
        print(json.dumps(data, indent=4))
    else:
        print("\n[!] Could not load configurations. Check your connection or Token.")
