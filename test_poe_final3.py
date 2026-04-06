import os
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool

os.environ["POE_API_KEY"] = "sk-poe-EqPAvDohzxmG-w_QTMyU6Y4RKaM5yXrFzpbRlt0N_tI"

@tool
def get_stock_data(symbol: str) -> str:
    """Get stock data"""
    return f"Data for {symbol}"

from tradingagents.llm_clients.openai_client import UnifiedChatOpenAI

llm = UnifiedChatOpenAI(
    model="GPT-5.4",
    api_key=os.environ["POE_API_KEY"],
    base_url="https://api.poe.com/v1",
)

try:
    print("Testing base LLM call with GPT-5.4 via Poe...")
    res1 = llm.invoke([HumanMessage(content="Hello")])
    print(f"Base call success: {res1.content[:50]}")
    
    print("\nTesting tools binding...")
    llm_with_tools = llm.bind_tools([get_stock_data])
    res2 = llm_with_tools.invoke([HumanMessage(content="Get stock data for AAPL")])
    print(f"Tools call success. Tool calls: {res2.tool_calls}")
except Exception as e:
    import traceback
    traceback.print_eximport os
from langchain_core.messages import HumanMess_ffnal3.py