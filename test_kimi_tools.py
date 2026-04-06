import os
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool

os.environ["MOONSHOT_API_KEY"] = "sk-KA1dbRWzBHnaYejz1XALrTk4RGqofyWaikmNIIhQdBewIPHr"

@tool
def get_stock_data(symbol: str) -> str:
    """Get stock data"""
    return f"Data for {symbol}"

from tradingagents.llm_clients.openai_client import UnifiedChatOpenAI

llm = UnifiedChatOpenAI(
    model="kimi-k2.5",
    api_key=os.environ["MOONSHOT_API_KEY"],
    base_url="https://api.moonshot.cn/v1",
)

try:
    print("Testing tools binding with kimi-k2.5...")
    llm_with_tools = llm.bind_tools([get_stock_data])
    
    # Kimi k2.5 shouldn't bind tools due to our patch, so it should just return normal text
    res = llm_with_tools.invoke([HumanMessage(content="Hello, analyze AAPL")])
    print(f"Success! Tool calls: {getattr(res, 'tool_calls', [])}")
    print(f"Response: {res.content[:50]}")
except Exception as e:
    import traceback
    traceback.print_exc()
    print(f"Error: {e}")
