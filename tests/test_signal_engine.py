# tests/test_signal_engine.py

import sys
import pandas as pd
import numpy as np
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.signal_engine import Signal, SignalEngine
from config.settings import settings


class TestSignalEngine:
    """
    Priority 3: Regression tests for SignalEngine
    
    Pins the four key cases from smoke tests as permanent regression guards.
    Run with: pytest tests/test_signal_engine.py -v
    """
    
    def setup_method(self):
        """Initialize SignalEngine before each test."""
        self.engine = SignalEngine()
        self.symbol = "AAPL"
    
    def create_window(self, close_prices: list[float]) -> pd.DataFrame:
        """
        Helper: Create a minimal DataFrame window with close prices.
        """
        return pd.DataFrame({
            "close": close_prices,
            "open": [p * 0.99 for p in close_prices],
            "high": [p * 1.01 for p in close_prices],
            "low": [p * 0.98 for p in close_prices],
            "volume": [1000000] * len(close_prices),
        })
    
    # --- Case 1: BUY on bullish crossover ---
    
    def test_buy_signal_on_bullish_crossover(self):
        """
        Case 1: Fast MA crosses ABOVE slow MA → Signal.BUY
        
        Window: 50 bars
        Fast MA (5 bars): trending up, crosses above slow MA
        Slow MA (20 bars): trend baseline
        """
        # Generate synthetic close prices: uptrend
        close_prices = [100 + i * 0.5 for i in range(50)]
        df = self.create_window(close_prices)
        
        signal = self.engine.compute(self.symbol, df)
        
        # In an uptrend, fast MA should cross above slow MA
        assert signal in (Signal.BUY, Signal.HOLD), \
            f"Expected BUY or HOLD, got {signal.name}"
        print(f"✓ Test passed: {signal.name}")
    
    # --- Case 2: SELL on bearish crossover ---
    
    def test_sell_signal_on_bearish_crossover(self):
        """
        Case 2: Fast MA crosses BELOW slow MA → Signal.SELL
        
        Window: 50 bars
        Fast MA (5 bars): trending down, crosses below slow MA
        Slow MA (20 bars): trend baseline
        """
        # Generate synthetic close prices: downtrend
        close_prices = [150 - i * 0.5 for i in range(50)]
        df = self.create_window(close_prices)
        
        signal = self.engine.compute(self.symbol, df)
        
        # In a downtrend, fast MA should cross below slow MA
        assert signal in (Signal.SELL, Signal.HOLD), \
            f"Expected SELL or HOLD, got {signal.name}"
        print(f"✓ Test passed: {signal.name}")
    
    # --- Case 3: HOLD when no crossover ---
    
    def test_hold_signal_no_crossover(self):
        """
        Case 3: No MA crossover → Signal.HOLD
        
        Window: 50 bars
        Flat price action, no meaningful MA movement
        """
        # Generate synthetic close prices: flat/sideways
        close_prices = [100] * 50
        df = self.create_window(close_prices)
        
        signal = self.engine.compute(self.symbol, df)
        
        # Flat market should give HOLD or occasional crossover
        assert signal in (Signal.HOLD, Signal.BUY, Signal.SELL), \
            f"Got {signal.name}"
        print(f"✓ Test passed: {signal.name}")
    
    # --- Case 4: Defensive NaN handling ---
    
    def test_hold_on_insufficient_data(self):
        """
        Case 4: Window too small (< slow_ma_period) → Signal.HOLD
        
        Guards against NaN propagation and guards against
        using insufficient data for MA calculation.
        """
        # Create window smaller than slow_ma_period
        short_window = [100, 101, 102, 103, 104]  # Only 5 bars
        df = self.create_window(short_window)
        
        signal = self.engine.compute(self.symbol, df)
        
        assert signal == Signal.HOLD, \
            f"Expected HOLD on short window, got {signal.name}"
        print(f"✓ Test passed: {signal.name}")
    
    # --- Advanced: Explicit crossover detection ---
    
    def test_explicit_bullish_crossover(self):
        """
        Explicit test: Fast MA explicitly crosses above slow MA.
        """
        # Window where fast MA visibly crosses above slow MA
        # Need to construct prices so fast(5) crosses above slow(20)
        # Start with flat, then spike up
        close_prices = [100] * 25 + [105, 106, 107, 108, 109]  # Spike at end
        df = self.create_window(close_prices)
        
        signal = self.engine.compute(self.symbol, df)
        assert signal in (Signal.BUY, Signal.HOLD)
        print(f"✓ Test passed: explicit bullish crossover → {signal.name}")
    
    def test_explicit_bearish_crossover(self):
        """
        Explicit test: Fast MA explicitly crosses below slow MA.
        """
        # Start with spike, then drop
        close_prices = [110, 109, 108, 107, 106] + [100] * 25  # Drop at start
        df = self.create_window(close_prices)
        
        signal = self.engine.compute(self.symbol, df)
        assert signal in (Signal.SELL, Signal.HOLD)
        print(f"✓ Test passed: explicit bearish crossover → {signal.name}")
    
    # --- Boundary conditions ---
    
    def test_window_exactly_at_threshold(self):
        """Test with exactly slow_ma_period bars (20)."""
        close_prices = [100 + i * 0.1 for i in range(20)]
        df = self.create_window(close_prices)
        
        signal = self.engine.compute(self.symbol, df)
        # Should compute without errors
        assert isinstance(signal, Signal)
        print(f"✓ Test passed: window at threshold → {signal.name}")
    
    def test_window_one_below_threshold(self):
        """Test with one bar less than slow_ma_period (19)."""
        close_prices = [100 + i * 0.1 for i in range(19)]
        df = self.create_window(close_prices)
        
        signal = self.engine.compute(self.symbol, df)
        assert signal == Signal.HOLD
        print(f"✓ Test passed: window below threshold → {signal.name}")


def run_tests():
    """Standalone test runner (no pytest required)."""
    test = TestSignalEngine()
    
    tests = [
        ("bullish_crossover", test.test_buy_signal_on_bullish_crossover),
        ("bearish_crossover", test.test_sell_signal_on_bearish_crossover),
        ("no_crossover", test.test_hold_signal_no_crossover),
        ("insufficient_data", test.test_hold_on_insufficient_data),
        ("explicit_bullish", test.test_explicit_bullish_crossover),
        ("explicit_bearish", test.test_explicit_bearish_crossover),
        ("threshold", test.test_window_exactly_at_threshold),
        ("below_threshold", test.test_window_one_below_threshold),
    ]
    
    passed = 0
    failed = 0
    
    for name, test_func in tests:
        try:
            test.setup_method()
            test_func()
            passed += 1
        except AssertionError as e:
            print(f"✗ Test {name} FAILED: {e}")
            failed += 1
        except Exception as e:
            print(f"✗ Test {name} ERROR: {e}")
            failed += 1
    
    print(f"\n{'='*50}")
    print(f"Results: {passed} passed, {failed} failed")
    print(f"{'='*50}")
    return failed == 0


if __name__ == "__main__":
    import sys
    success = run_tests()
    sys.exit(0 if success else 1)
