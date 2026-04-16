import requests
import json
import time

# --- CONFIGURATION ---
BASE_URL = "http://localhost:8000"  # Update this to your ConfigHub server URL if different
PROJECT_TOKEN = "proj_DqStcb44H-Bnu6oI6w_vo6E6omhYmFsS"

def fetch_project_config():
    """
    Fetches all configurations and API keys for the project tied to the token.
    Uses the X-Project-Token header required by the ConfigHub API.
    """
    url = f"{BASE_URL}/api/v1/config/"
    headers = {
        "X-Project-Token": PROJECT_TOKEN,
        "Content-Type": "application/json"
    }
    
    print(f"\n[1] Fetching configuration for token: {PROJECT_TOKEN[:10]}...")
    try:
        response = requests.get(url, headers=headers)
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Success! Connected to Project: {data.get('project')}")
            # Print API Keys
            if data.get('api_keys'):
                print(f"🔑 API Keys ({len(data.get('api_keys'))}):")
                for key_name, key_val in data.get('api_keys', {}).items():
                    print(f"   - {key_name}: {key_val[:8]}...")
            
            # Print Configurations (NEW)
            if data.get('configs'):
                print(f"\n⚙️ Configurations Found ({len(data.get('configs'))}):")
                for key, val in data.get('configs', {}).items():
                    print(f"   - {key}: {val}")
            
            return data
        else:
            print(f"❌ Failed to fetch config. Status: {response.status_code}")
            print(response.text)
            return None
    except Exception as e:
        print(f"❌ Connection Error: {str(e)}")
        return None

def log_api_hit(service_name, hits=1):
    """
    Reports third-party API usage back to ConfigHub.
    Supports both Authorization and X-Project-Token for broad compatibility.
    """
    url = f"{BASE_URL}/api/v1/log-api-hit/"
    headers = {
        "X-Project-Token": PROJECT_TOKEN,
        "Authorization": f"Bearer {PROJECT_TOKEN}",
        "Content-Type": "application/json"
    }
    payload = {
        "service": service_name,
        "hits": hits
    }
    
    print(f"\n[2] Logging {hits} hit(s) for service '{service_name}'...")
    try:
        response = requests.post(url, headers=headers, json=payload)
        if response.status_code == 200:
            print(f"✅ Hit recorded successfully in Project Counter.")
            return True
        else:
            print(f"❌ Failed to log hit. Status: {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ Log Error: {str(e)}")
        return False

if __name__ == "__main__":
    print("🚀 ConfigHub API Connector & Hit Tester (DYNAMIC MODE)")
    print("="*40)
    
    # 1. Fetching dynamically from the server
    config_data = fetch_project_config()
    
    if config_data and config_data.get('api_keys'):
        print("\n⚡ Dynamic Discovery: Identified services in this project.")
        
        # 2. Iterate through ACTUAL keys found in the project
        for key_name, key_val in config_data.get('api_keys', {}).items():
            # In your project, the service name is associated with the key
            # For this test, let's assume the service name is what you want to track
            # Based on your setup, we'll try to determine the service name or use the key name
            
            service_to_log = key_name # Defaulting to the identifier like 'API_KEY'
            
            # If the config data includes service metadata, we use it. 
            # Otherwise, we log against the identifier shown in your screenshot.
            log_api_hit(service_to_log, hits=3)
            time.sleep(1)
        
        print("\n" + "="*40)
        print("🎉 Dynamic Simulation Complete!")
        print("Your Dashboard now shows hits for the ACTUAL keys found in your project.")
    else:
        print("\n⚠️ No API keys found in this project to test with.")
