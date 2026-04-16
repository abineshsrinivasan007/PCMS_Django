import requests
import concurrent.futures
import time

# --- PRODUCTION CONFIG ---
BASE_URL = "http://localhost:8000"
PROJECT_TOKEN = "proj_DqStcb44H-Bnu6oI6w_vo6E6omhYmFsS"
SERVICE_NAME = "MISTRAL_AI"
TOTAL_REQUESTS = 1   # Single request test
HITS_PER_REQUEST = 1 # Exactly 1 hit
EXPECTED_TOTAL = TOTAL_REQUESTS * HITS_PER_REQUEST # Total 1 Hit

def send_atomic_hit(request_id):
    """Simulates a single production service node reporting usage."""
    url = f"{BASE_URL}/api/v1/log-api-hit/"
    headers = {"X-Project-Token": PROJECT_TOKEN, "Content-Type": "application/json"}
    payload = {"service": SERVICE_NAME, "hits": HITS_PER_REQUEST}
    
    try:
        start = time.time()
        response = requests.post(url, headers=headers, json=payload, timeout=5)
        latency = (time.time() - start) * 1000
        if response.status_code == 200:
            return True, latency
        return False, 0
    except Exception:
        return False, 0

if __name__ == "__main__":
    print(f"🔥 Starting Production Load Test: {SERVICE_NAME}")
    print(f"🚀 Goal: Log {EXPECTED_TOTAL} total hits across {TOTAL_REQUESTS} parallel threads.")
    print("-" * 50)

    start_time = time.time()
    success_count = 0
    latencies = []

    # Using ThreadPoolExecutor to simulate high-concurrency production traffic
    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        futures = [executor.submit(send_atomic_hit, i) for i in range(TOTAL_REQUESTS)]
        
        for future in concurrent.futures.as_completed(futures):
            success, latency = future.result()
            if success:
                success_count += 1
                latencies.append(latency)
            if success_count % 10 == 0:
                print(f"📊 Progress: {success_count}/{TOTAL_REQUESTS} requests completed...")

    end_time = time.time()
    avg_latency = sum(latencies)/len(latencies) if latencies else 0

    print("-" * 50)
    print("✅ LOAD TEST COMPLETE")
    print(f"⏱️  Total Time: {end_time - start_time:.2f} seconds")
    print(f"⚡ Avg Latency: {avg_latency:.2f}ms per request")
    print(f"📈 Total Hits Sent: {EXPECTED_TOTAL}")
    print("\n👉 CHECK YOUR DASHBOARD NOW!")
    print(f"You should see {SERVICE_NAME} with exactly {EXPECTED_TOTAL} or more hits.")
    print("=" * 50)
