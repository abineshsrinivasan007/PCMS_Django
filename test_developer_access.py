import requests
import os

def test_developer_client_access():
    """
    Verifies that a Client (Developer) token can fetch configs 
    when authorized for a specific project.
    """
    # 1. Configuration
    # This is a Client Token, not a Project Token
    CLIENT_TOKEN = "059aa3da-45df-496c-a4fb-e4d2a035cbf9"
    PROJECT_SLUG = "test-project"
    
    # URL must include the project slug when using a Client Token
    url = f"http://localhost:8001/api/v1/config/?project={PROJECT_SLUG}"
    headers = {"X-Project-Token": CLIENT_TOKEN}

    print(f"--- Verifying Developer (Client) Access ---")
    print(f"Token: {CLIENT_TOKEN}")
    print(f"Project: {PROJECT_SLUG}")

    try:
        response = requests.get(url, headers=headers)
        if response.status_code == 200:
            data = response.json()
            print(f"SUCCESS: Synced {len(data['configs'])} configs.")
            print(f"Project Name: {data['project']}")
            print(f"Environment: {data['environment']}")
        else:
            print(f"FAILED: {response.status_code}")
            print(response.text)
            
    except Exception as e:
        print(f"ERROR: {e}")

if __name__ == "__main__":
    test_developer_client_access()
