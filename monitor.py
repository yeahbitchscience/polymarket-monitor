import requests
import json
import time
import os
from dotenv import load_dotenv
from datetime import datetime

# Load environment variables
load_dotenv()

DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL")
DISCORD_STATUS_WEBHOOK_URL = os.getenv("DISCORD_STATUS_WEBHOOK_URL")
MIN_BET_AMOUNT = 2000  # USD

class PolymarketMonitor:
    def __init__(self):
        self.api_url = "https://data-api.polymarket.com/trades"
        self.seen_transactions = set()
        self.last_poll_time = time.time()
        self.market_cache = {} # Cache slug -> created_at timestamp
        print(f"Monitor started. Tracking bets >= ${MIN_BET_AMOUNT}")

    # ... (rest of methods) ...

    def send_discord_message(self, title, description, color=0x3498db):
        """Helper to send generic status messages to Discord (Status Webhook)."""
        # Use Status Webhook if available, otherwise fallback to main
        url = DISCORD_STATUS_WEBHOOK_URL if DISCORD_STATUS_WEBHOOK_URL else DISCORD_WEBHOOK_URL
        
        if not url:
            return

        embed = {
            "title": title,
            "description": description,
            "color": color,
            "footer": {
                "text": f"Polymarket Insider Monitor • {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
            }
        }
        try:
            requests.post(url, json={"embeds": [embed]})
        except Exception as e:
            print(f"Failed to send Discord message: {e}")

    def run(self):
        print("Initializing... Fetching recent trades to avoid duplicate alerts...")
        initial_trades = self.get_trades()
        for t in initial_trades:
            self.seen_transactions.add(t.get('transactionHash'))
        
        print(f"Initialized with {len(self.seen_transactions)} recent transactions.")
        print(f"Tracking bets >= ${MIN_BET_AMOUNT} from LOW ACTIVITY wallets (<20 bets).")
        
        # Notify Discord that bot has started
        self.send_discord_message(
            "🟢 Monitor Online (AWS Mode)", 
            f"Bot started successfully.\nThreshold: ${MIN_BET_AMOUNT}\nTracking: Low Activity (<20 bets) & Insiders\nHeartbeat: Every 1 Hour",
            color=0x2ecc71 # Green
        )
        
        start_time = time.time()
        last_heartbeat = start_time
        trades_scanned_session = 0
        
        while True:
            try:
                high_value_trades = self.process_trades()
                for trade in high_value_trades:
                    self.send_discord_alert(trade)
                
                trades_scanned_session += len(high_value_trades) 
                
                # Heartbeat every 1 hour (3600 seconds)
                if time.time() - last_heartbeat > 3600:
                    uptime = time.time() - start_time
                    uptime_str = f"{uptime/3600:.1f} hours"
                    self.send_discord_message(
                        "💓 System Heartbeat", 
                        f"I am still alive and scanning.\n**Uptime:** {uptime_str}",
                        color=0x95a5a6 # Grey
                    )
                    last_heartbeat = time.time()

                time.sleep(2)
                
            except KeyboardInterrupt:
                print("Stopping monitor...")
                self.send_discord_message("🔴 Monitor Stopping", "Manual shutdown command received.", color=0xe74c3c)
                break
            except Exception as e:
                print(f"Unexpected error in loop: {e}")
                time.sleep(5)

    def get_trades(self):
        try:
            response = requests.get(self.api_url)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            print(f"Error fetching trades: {e}")
            return []

    def get_trade_history(self, wallet):
        """Fetch all past trades for a wallet to analyze behavior."""
        url = "https://data-api.polymarket.com/activity"
        params = {
            "user": wallet,
            "type": "TRADE",
            "limit": 100 # Analyzing last 100 trades is sufficient
        }
        try:
            r = requests.get(url, params=params)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            print(f"Error checking trade history for {wallet}: {e}")
            return []
            
    def get_market_creation_time(self, slug):
        """Get market creation time with caching."""
        if slug in self.market_cache:
            return self.market_cache[slug]
            
        # Gamma API for markets: https://gamma-api.polymarket.com/events?slug=...
        # Or /markets?slug=...
        # Let's try to query by slug.
        url = "https://gamma-api.polymarket.com/events"
        params = {"slug": slug}
        try:
            r = requests.get(url, params=params)
            if r.status_code == 200:
                data = r.json()
                # data is usually a list of events matching, or single dict?
                # Gamma API usually returns list.
                if isinstance(data, list) and len(data) > 0:
                    created_at_str = data[0].get('createdAt')
                    # Format is usually ISO 8601: "2024-01-01T12:00:00Z"
                    if created_at_str:
                        # Parse to timestamp
                        dt = datetime.fromisoformat(created_at_str.replace('Z', '+00:00'))
                        ts = dt.timestamp()
                        self.market_cache[slug] = ts
                        return ts
        except Exception as e:
            print(f"Error fetching market info for {slug}: {e}")
        
        # Cache failure as 0 so we don't spam API
        self.market_cache[slug] = 0
        return 0

    def analyze_trader(self, wallet, current_trade_value, current_market_slug, current_price, current_timestamp):
        """
        Analyze trader history for indicators.
        Returns: (is_target, indicators, account_age_str)
        """
        history = self.get_trade_history(wallet)
        total_trades = len(history)
        
        # 1. Low Activity Check
        is_low_activity = total_trades < 20
        
        if not is_low_activity:
            return False, [], "N/A" # Not target audience
            
        # Helper to get age string
        earliest_ts = self.get_earliest_activity_time(wallet)
        if earliest_ts == 0:
            age_str = "Unknown"
        else:
            age_sec = current_timestamp - earliest_ts
            if age_sec < 3600:
                age_str = f"{age_sec/60:.0f} mins ago"
            elif age_sec < 86400:
                age_str = f"{age_sec/3600:.1f} hours ago"
            else:
                days = age_sec / 86400
                age_str = f"{days:.1f} days ago"

        indicators = []
        
        # Data for indicators
        total_wagered = 0
        market_counts = {}
        recent_bets_on_this_event = 0
        
        for t in history:
            size = float(t.get('size', 0))
            price = float(t.get('price', 0)) 
            val = size * price 
            total_wagered += val
            
            slug = t.get('slug') or t.get('marketSlug') or "unknown"
            market_counts[slug] = market_counts.get(slug, 0) + 1
            
            # For Rapid Accumulator
            t_ts = t.get('timestamp', 0)
            if slug == current_market_slug and (current_timestamp - t_ts) <= 600: # 10 minutes
                recent_bets_on_this_event += 1

        avg_bet = total_wagered / total_trades if total_trades > 0 else 0
        
        # 2. High Conviction
        if total_trades > 0 and current_trade_value > (avg_bet * 5):
            indicators.append("🔥 **High Conviction** (Bet is >5x their avg)")

        # 3. Single Minded
        current_market_count = market_counts.get(current_market_slug, 0)
        if total_trades > 0:
            concentration = current_market_count / total_trades
            if concentration >= 0.8:
                indicators.append("🎯 **Single Minded** (>80% bets on this event)")
        
        if total_trades == 0:
            indicators.append("✨ **Fresh Wallet** (First bet!)")
            
        # 4. Market Sniper
        created_at = self.get_market_creation_time(current_market_slug)
        if created_at > 0:
            age_seconds = current_timestamp - created_at
            if age_seconds < 3600: # 1 Hour
                indicators.append("🚀 **Market Sniper** (Market < 1h old)")

        # 5. Rapid Accumulator
        if recent_bets_on_this_event >= 5:
            indicators.append("⏱️ **Rapid Accumulator** (5+ bets in 10m)")
            
        # 6. Contrarian
        if current_price < 0.20:
             indicators.append(f"🎲 **Contrarian** (Odds < 20%: {current_price:.2f})")

        return True, indicators, age_str

    def process_trades(self):
        trades = self.get_trades()
        new_high_value_trades = []
        
        for trade in trades:
            tx_hash = trade.get('transactionHash')
            if tx_hash in self.seen_transactions:
                continue
            
            self.seen_transactions.add(tx_hash)
            
            size = float(trade.get('size', 0))
            price = float(trade.get('price', 0))
            value = size * price
            
            # Core Trigger: > $2000
            if value >= MIN_BET_AMOUNT:
                wallet = trade.get('proxyWallet')
                slug = trade.get('eventSlug', '') # Use eventSlug for market info
                if not slug: slug = trade.get('slug', '')
                
                trade_ts = trade.get('timestamp', time.time())
                
                print(f"Checking >$2k trade from {wallet}...")
                
                # Analyze Trader
                is_target, indicators, age_str = self.analyze_trader(wallet, value, slug, price, trade_ts)
                
                if is_target:
                    print(f" >>> LOW ACTIVITY WHALE CONFIRMED! Indicators: {len(indicators)} <<<")
                    trade_data = {
                        'title': trade.get('title', 'Unknown Market'),
                        'outcome': trade.get('outcome', 'Unknown'),
                        'side': trade.get('side', 'Unknown'),
                        'size': size,
                        'price': price,
                        'value': value,
                        'timestamp': trade_ts,
                        'slug': slug,
                        'icon': trade.get('icon', ''),
                        'pseudonym': trade.get('pseudonym', 'Anonymous'),
                        'url': f"https://polymarket.com/event/{slug}",
                        'wallet': wallet,
                        'indicators': indicators,
                        'account_age': age_str
                    }
                    new_high_value_trades.append(trade_data)
                else:
                    print(" -> Exprienced trader (>20 bets). Ignored.")

        return new_high_value_trades

    def send_discord_alert(self, trade):
        if not DISCORD_WEBHOOK_URL:
            # print(f" [!] Missing Webhook URL. {trade['title']}")
            return

        color = 0x00FFFF # Cyan for Low Activity

        # Format Indicators
        indicator_text = "\n".join(trade['indicators']) if trade['indicators'] else "Low Activity Wallet (<20 bets)"

        embed = {
            "title": "🐋 LOW ACTIVITY WHALE ALERT! 🐋",
            "description": f"{indicator_text}\n\n**Placed a ${trade['value']:,.0f} bet!**",
            "url": trade['url'],
            "color": color,
            "thumbnail": {"url": trade['icon']} if trade['icon'] else {},
            "fields": [
                {"name": "Market", "value": f"[{trade['title']}]({trade['url']})", "inline": False},
                {"name": "Outcome", "value": f"{trade['outcome']}", "inline": True},
                {"name": "Side", "value": f"{trade['side']}", "inline": True},
                {"name": "Amount", "value": f"${trade['value']:,.2f}", "inline": False},
                {"name": "Price", "value": f"{trade['price']:.4f}", "inline": True},
                {"name": "Account Created", "value": trade['account_age'], "inline": True},
                {"name": "Wallet", "value": f"[{trade['pseudonym']}](https://polymarket.com/profile/{trade['wallet']})", "inline": False},
                {"name": "Links", "value": f"[View Market]({trade['url']}) | [View Profile](https://polymarket.com/profile/{trade['wallet']})", "inline": False}
            ],
            "footer": {
                "text": f"Polymarket Insider Monitor • {datetime.fromtimestamp(trade['timestamp'])}"
            }
        }

        try:
            r = requests.post(DISCORD_WEBHOOK_URL, json={"embeds": [embed]})
            r.raise_for_status()
            print(f"Sent alert for {trade['title']}")
        except Exception as e:
            print(f"Failed to send Discord alert: {e}")

    def send_discord_message(self, title, description, color=0x3498db):
        """Helper to send generic status messages to Discord (Status Webhook)."""
        # Use Status Webhook if available, otherwise fallback to main
        url = DISCORD_STATUS_WEBHOOK_URL if DISCORD_STATUS_WEBHOOK_URL else DISCORD_WEBHOOK_URL
        
        if not url:
            return

        embed = {
            "title": title,
            "description": description,
            "color": color,
            "footer": {
                "text": f"Polymarket Insider Monitor • {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
            }
        }
        try:
            requests.post(url, json={"embeds": [embed]})
        except Exception as e:
            print(f"Failed to send Discord message: {e}")

    def run(self):
        print("Initializing... Fetching recent trades to avoid duplicate alerts...")
        initial_trades = self.get_trades()
        for t in initial_trades:
            self.seen_transactions.add(t.get('transactionHash'))
        
        print(f"Initialized with {len(self.seen_transactions)} recent transactions.")
        print(f"Tracking bets >= ${MIN_BET_AMOUNT} from LOW ACTIVITY wallets (<20 bets).")
        
        # Notify Discord that bot has started
        self.send_discord_message(
            "🟢 Monitor Online (AWS Mode)", 
            f"Bot started successfully.\nThreshold: ${MIN_BET_AMOUNT}\nTracking: Low Activity (<20 bets) & Insiders\nHeartbeat: Every 1 Hour",
            color=0x2ecc71 # Green
        )
        
        start_time = time.time()
        last_heartbeat = start_time
        trades_scanned_session = 0
        
        while True:
            try:
                high_value_trades = self.process_trades()
                for trade in high_value_trades:
                    self.send_discord_alert(trade)
                
                trades_scanned_session += len(high_value_trades) 
                
                # Heartbeat every 1 hour (3600 seconds)
                if time.time() - last_heartbeat > 3600:
                    uptime = time.time() - start_time
                    uptime_str = f"{uptime/3600:.1f} hours"
                    self.send_discord_message(
                        "💓 System Heartbeat", 
                        f"I am still alive and scanning.\n**Uptime:** {uptime_str}",
                        color=0x95a5a6 # Grey
                    )
                    last_heartbeat = time.time()

                time.sleep(2)
                
            except KeyboardInterrupt:
                print("Stopping monitor...")
                self.send_discord_message("🔴 Monitor Stopping", "Manual shutdown command received.", color=0xe74c3c)
                break
            except Exception as e:
                print(f"Unexpected error in loop: {e}")
                time.sleep(5)

if __name__ == "__main__":
    monitor = PolymarketMonitor()
    monitor.run()
