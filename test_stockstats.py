from tradingagents.dataflows.y_finance import get_stock_stats_indicators_window
from tradingagents.dataflows.config import get_config

try:
    print("Testing get_indicators...")
    res = get_stock_stats_indicators_window("AAPL", "macds", "2026-03-22", 30)
    print("Success! First 200 chars:")
    print(res[:200])
except Exception as e:
    import traceback
    traceback.print_exc()
    print(f"Error: {e}")
