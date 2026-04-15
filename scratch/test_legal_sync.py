import requests
import sys

def test_api_connection():
    HUB_URL = "http://127.0.0.1:8000/api/v1/config/"
    TOKEN = "proj_wLnXkF7uByfToFDz0QWE9UgyXL5HslAU"

    print(f"Attempting to sync Legal Authflow Backend...")
    try:
        response = requests.get(HUB_URL, headers={"X-Project-Token": TOKEN})
        if response.status_code == 200:
            print("SUCCESS: Config fetched successfully!")
            print(response.json())
        else:
            print(f"FAILED: {response.status_code}")
            print(response.text)
    except Exception as e:
        print(f"CONNECTION ERROR: {e}")

if __name__ == "__main__":
    test_api_connection()
