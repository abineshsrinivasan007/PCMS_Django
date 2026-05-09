import requests
import os

def initialize_app_config():
    """
    Fetches ALL dashboard configs and automatically injects them 
    into the system environment. No manual mapping required.
    """
    url = "http://localhost:8001/api/v1/config/"
    headers = {"X-Project-Token": "proj_9nWwXIAGkrCa7NvfKzBz5D9E07TjA5Sa"}

    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        print(response)
        data = response.json()
       
        # Automatically inject ALL Configs into Environment Variables
        for key, value in data.get('configs', {}).items():
            os.environ[key] = str(value)
            
        # Automatically inject ALL API Keys into Environment Variables
        for key, value in data.get('api_keys', {}).items():
            os.environ[key] = str(value)

        print(f"Synced {len(data['configs'])} configs & {len(data['api_keys'])} keys.")
        print(f"Project: {data['project']} | Version: {data['version']}")
        
        print("\n--- Configurations ---")
        for key, value in data.get('configs', {}).items():
            print(f"{key}: {value}")
            
        print("\n--- API Keys ---")
        for key, value in data.get('api_keys', {}).items():
            # Masking for safety in print, though they are in os.environ
            masked = f"{value[:8]}...{value[-4:]}" if len(str(value)) > 12 else "********"
            print(f"{key}: {masked}")
        
    except Exception as e:
        print(f"Using local fallbacks. Sync failed: {e}")

# Call this at the top of your main file
initialize_app_config()
