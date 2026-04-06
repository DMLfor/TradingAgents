import os
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool

os.environ["POE_API_KEY"] = "sk-poe-EqPAvDohzxmG-w_QTMyU6Y4RKaM5yXrFzpbRlt0N_tI"

@tool
def get_stock_data(symbol: str) -> str:
    """Get stock data"""
    return f"Data for {symbol}"

from tradingagents.llm_clients.openai_client import UnifiedChatOpenAI

llm = UnifiedChatOpenAI(
    model="GPT-4o-Mini",
    api_key=os.environ["POE_API_KEY"],
    base_url="https://api.poe.com/v1",
)

llm_with_tools = llm.bind_tools([get_stock_data])

try:
    response = llm_with_tools.invoke([
        SystemMessage(content="You are a market analyst. You must use tools to get data."),
        HumanMessage(content="Analyze AAPL")
    ])
    print(f"Success! Response: {response}")
except Exception as e:
    import traceback
    traceback.print_exc()
    print(f"Error: {e}")
