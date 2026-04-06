import os
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
import json

os.environ["POE_API_KEY"] = "sk-poe-EqPAvDohzxmG-w_QTMyU6Y4RKaM5yXrFzpbRlt0N_tI"

@tool
def get_weather(location: str) -> str:
    """Get the current weather in a given location."""
    return f"The weather in {location} is sunny."

# This is testing the exact implementation we use
from tradingagents.llm_clients.openai_client import UnifiedChatOpenAI

llm = UnifiedChatOpenAI(
    model="GPT-4o-Mini",
    api_key=os.environ["POE_API_KEY"],
    base_url="https://api.poe.com/v1",
)

llm_with_tools = llm.bind_tools([get_weather])

try:
    response = llm_with_tools.invoke([HumanMessage(content="What is the weather in Tokyo?")])
    print(f"Success! Response: {response}")
except Exception as e:
    print(f"Error: {e}")
