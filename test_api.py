import requests
import json

def get_recent_trades():
    url = "https://data-api.polymarket.com/trades"
    try:
        response = requests.get(url)
        response.raise_for_status()
        data = response.json()
        with open('sample_trades.json', 'w') as f:
            json.dump(data[:5], f, indent=2)
        print("Saved sample trades to sample_trades.json")
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    get_recent_trades()
