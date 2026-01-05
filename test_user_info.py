import requests
import json
from datetime import datetime, timedelta

SAMPLE_WALLET = "0xe32ceb14176cfb28ea571bdfe90d9ccc9c1edb1b"

def check_activity(wallet):
    url = "https://data-api.polymarket.com/activity"
    
    # Check all activity to find "creation" (first ever activity)
    params_all = {
        "user": wallet,
        "limit": 5,
        "sortBy": "TIMESTAMP",
        "sortDirection": "ASC" # Oldest first
    }
    
    print(f"--- Checking First Activity (Creation?) ---")
    try:
        r = requests.get(url, params=params_all)
        if r.status_code == 200:
            data = r.json()
            if data:
                first_event = data[0]
                print(f"First Event Type: {first_event.get('type')}")
                print(f"First Event Time: {first_event.get('timestamp')}")
                print(f"First Event Date: {datetime.fromtimestamp(first_event.get('timestamp', 0))}")
            else:
                print("No activity found.")
        else:
            print(f"Request Failed: {r.status_code} - {r.text}")
    except Exception as e:
        print(f"Error: {e}")

    # Check trade history specifically
    params_trades = {
        "user": wallet,
        "type": "TRADE",
        "limit": 100 # Get enough to check count
    }
    
    print(f"\n--- Checking Trade History ---")
    try:
        r = requests.get(url, params=params_trades)
        if r.status_code == 200:
            data = r.json()
            print(f"Total Trades Returned: {len(data)}")
            if data:
                print(f"Sample Trade 1: {data[0].get('timestamp')} - {data[0].get('side')} {data[0].get('size')}")
        else:
             print(f"Request Failed: {r.status_code} - {r.text}")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_activity(SAMPLE_WALLET)
