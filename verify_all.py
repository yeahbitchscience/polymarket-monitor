import unittest
from unittest.mock import MagicMock, patch
import time
from monitor import PolymarketMonitor

class TestPolymarketMonitor(unittest.TestCase):
    def setUp(self):
        self.monitor = PolymarketMonitor()
        self.now = time.time()

    def test_insider_logic_snipers(self):
        """Test Market Sniper logic"""
        # Market created 500s ago (< 1h)
        self.monitor.get_market_creation_time = MagicMock(return_value=self.now - 500)
        self.monitor.get_trade_history = MagicMock(return_value=[]) # No history
        self.monitor.get_earliest_activity_time = MagicMock(return_value=self.now - 1000) # Created recently
        
        is_target, flags, age = self.monitor.analyze_trader("0xSniper", 5000, "slug", 0.5, self.now)
        
        self.assertTrue(is_target)
        self.assertTrue(any("Sniper" in f for f in flags))
        self.assertIn("mins ago", age)

    def test_low_activity_logic(self):
        """Test Low Activity logic"""
        # 5 Previous bets -> Low Activity
        mock_history = [{'slug': 'slug', 'timestamp': self.now - 1000, 'size': 100, 'price': 0.5} for _ in range(5)]
        self.monitor.get_trade_history = MagicMock(return_value=mock_history)
        self.monitor.get_market_creation_time = MagicMock(return_value=self.now - 100000)
        self.monitor.get_earliest_activity_time = MagicMock(return_value=self.now - 50000) # Old account
        
        is_target, flags, age = self.monitor.analyze_trader("0xLowAct", 5000, "slug", 0.5, self.now)
        
        self.assertTrue(is_target) # < 20 bets
        self.assertFalse(any("Fresh" in f for f in flags)) # Not fresh
        self.assertIn("hours ago", age)

    def test_active_trader_exclusion(self):
        """Test ignoring active traders"""
        # 30 Previous bets -> Should be ignored
        self.monitor.get_trade_history = MagicMock(return_value=[{}] * 30)
        
        is_target, _, _ = self.monitor.analyze_trader("0xActive", 5000, "slug", 0.5, self.now)
        self.assertFalse(is_target)

    @patch('requests.post')
    def test_alert_structure(self, mock_post):
        """Test Discord Alert Embed Structure"""
        # Mock env vars
        with patch('monitor.DISCORD_WEBHOOK_URL', 'http://fake.com'):
            fake_trade = {
                'title': 'Test Market',
                'url': 'http://market.url',
                'outcome': 'Yes',
                'side': 'BUY',
                'value': 2500,
                'price': 0.5,
                'size': 5000,
                'pseudonym': 'Whale',
                'wallet': '0x123',
                'timestamp': self.now,
                'icon': '',
                'indicators': ['🔥 High Conviction'],
                'account_age': '2 days ago'
            }
            
            self.monitor.send_discord_alert(fake_trade)
            
            # Verify call
            self.assertTrue(mock_post.called)
            args, kwargs = mock_post.call_args
            embed = kwargs['json']['embeds'][0]
            
            # Check Fields
            fields = {f['name']: f['value'] for f in embed['fields']}
            
            self.assertIn('Market', fields)
            self.assertIn('[Test Market](http://market.url)', fields['Market']) # Link check
            self.assertIn('Account Created', fields)
            self.assertEqual(fields['Account Created'], '2 days ago')
            self.assertIn('Links', fields)
            
    @patch('requests.post')
    def test_status_webhook_routing(self, mock_post):
        """Test that status messages go to status webhook"""
        # Mock env vars
        with patch('monitor.DISCORD_STATUS_WEBHOOK_URL', 'http://status.com'):
            self.monitor.send_discord_message("Title", "Desc")
            
            args, _ = mock_post.call_args
            self.assertEqual(args[0], 'http://status.com')

if __name__ == '__main__':
    print("Running Final Verification Suite...")
    unittest.main()
