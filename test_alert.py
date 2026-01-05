from monitor import PolymarketMonitor
from unittest.mock import MagicMock
import time

def test_composite_logic():
    monitor = PolymarketMonitor()
    now = time.time()
    current_value = 5000
    slug = "market-A"

    # Mock Market Info for non-snipers (old market)
    monitor.get_market_creation_time = MagicMock(return_value=now - 100000) 

    # Case 1: Active Trader (30 bets) -> Should FAIL
    monitor.get_trade_history = MagicMock(return_value=[{}] * 30)
    monitor.get_earliest_activity_time = MagicMock(return_value=now - 5000)
    is_target, _, _ = monitor.analyze_trader("0xActive", current_value, slug, 0.5, now)
    print(f"Active Trader: {is_target} (Expected: False)")

    # Case 2: Contrarian (< 0.20 price)
    monitor.get_trade_history = MagicMock(return_value=[])
    monitor.get_earliest_activity_time = MagicMock(return_value=now - 5000)
    is_target, flags, age = monitor.analyze_trader("0xContrarian", current_value, slug, 0.15, now)
    print(f"Contrarian: {any('Contrarian' in f for f in flags)} (Expected: True)")
    print(f"Age: {age}")

    # Case 3: Market Sniper (Market < 1h old)
    monitor.get_market_creation_time = MagicMock(return_value=now - 500) # 500s old
    monitor.get_trade_history = MagicMock(return_value=[])
    monitor.get_earliest_activity_time = MagicMock(return_value=now - 5000)
    is_target, flags, _ = monitor.analyze_trader("0xSniper", current_value, slug, 0.5, now)
    print(f"Sniper: {any('Sniper' in f for f in flags)} (Expected: True)")

    # Case 4: Rapid Accumulator (6 bets in last minute)
    monitor.get_market_creation_time = MagicMock(return_value=now - 100000)
    mock_history = [{'slug': slug, 'timestamp': now - 10, 'size': 10, 'price': 0.5} for _ in range(6)]
    monitor.get_trade_history = MagicMock(return_value=mock_history)
    monitor.get_earliest_activity_time = MagicMock(return_value=now - 5000)
    is_target, flags, _ = monitor.analyze_trader("0xRapid", current_value, slug, 0.5, now)
    print(f"Accumulator: {any('Accumulator' in f for f in flags)} (Expected: True)")

if __name__ == "__main__":
    test_composite_logic()
