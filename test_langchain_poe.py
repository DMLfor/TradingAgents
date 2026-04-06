import os
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage

os.environ["POE_API_KEY"] = "sk-poe-EqPAvDohzxmG-w_QTMyU6Y4RKaM5yXrFzpbRlt0N_tI"

llm = ChatOpenAI(
    model="GPT-4o-Mini",
    api_key=os.environ["POE_API_KEY"],
    base_url="https://api.poe.com/v1",
    temperature=0,
)

try:
    response = llm.invoke([HumanMessage(content="Hello")])
    print(f"Success! Response: {response.content}")
except Exception as e:
    print(f"Error: {e}")
