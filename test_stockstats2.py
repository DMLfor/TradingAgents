from tradingagents.dataflows.stockstats_utils import StockstatsUtils

try:
    print("Testing get_stock_stats...")
    res = StockstatsUtils.get_stock_stats("AAPL", "macds", "2026-03-22")
    print(f"Success! Result: {res}")
except Exception as e:
    import traceback
    traceback.print_exc()
    print(f"Error: {e}")
