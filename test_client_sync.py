import requests
import json

# --- CONFIGURATION (Change these to your real values from the dashboard) ---
PCMS_URL = "http://localhost:8000/api/v1/config/"
CLIENT_TOKEN = "cli_036a291993a8472796fedddba3fa9979" # Real token from ABC Groups
PROJECT_SLUG = "legal-authflow"               # First project in system
# ---------------------------------------------------------------------------

def sync_configurations():
    print(f"--- Attempting to sync with ConfigHub ---")

    params = {
        'token': CLIENT_TOKEN,
        'project': PROJECT_SLUG
    }

    try:
        response = requests.get(PCMS_URL, params=params)
        
        if response.status_code == 200:
            data = response.json()
            print("\n[SUCCESS] Configurations Synced!")
            print(f"Project: {data['project']}")
            print(f"Environment: {data['environment']}")
            print(f"Version: {data['version']}")
            
            print("\n--- Configurations Received ---")
            print(json.dumps(data['configurations'], indent=4))
            
            print("\n--- API Keys Received ---")
            print(json.dumps(data['api_keys'], indent=4))
            
            # In a real Django project, you would do:
            # os.environ['DB_PASSWORD'] = data['configurations']['DB_PASSWORD']
        else:
            print(f"\n[ERROR] Failed to sync. Status Code: {response.status_code}")
            print(f"Message: {response.json().get('error')}")

    except Exception as e:
        print(f"\n[CONNECTION ERROR] Could not reach PCMS server: {e}")

if __name__ == "__main__":
    sync_configurations()
