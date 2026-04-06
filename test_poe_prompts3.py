import os
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool

os.environ['POE_API_KEY'] = 'sk-poe-EqPAvDohzxmG-w_QTMyU6Y4RKaM5yXrFzpbRlt0N_tI'

@tool
def get_stock_data(symbol: str) -> str:
    '''Get stock data'''
    return f'Data for {symbol}'

@tool
def get_indicators(symbol: str, indicators: list) -> str:
    '''Get stock indicators'''
    return f'Indicators for {symbol}'

from tradingagents.llm_clients.openai_client import UnifiedChatOpenAI

llm = UnifiedChatOpenAI(
    model='GPT-4o-Mini',
    api_key=os.environ['POE_API_KEY'],
    base_url='https://api.poe.com/v1',
)

prompt = ChatPromptTemplate.from_messages(
    [
        (
            'system',
            'You are a helpful AI assistant. Use the tools.'
        ),
        MessagesPlaceholder(variable_name='messages'),
    ]
)

chain = prompt | llm.bind_tools([get_stock_data, get_indicators])

try:
    response = chain.invoke({'messages': [HumanMessage(content='Analyze AAPL using indicators')]})
    print(f'Success! Response: {response}')
except Exception as e:
    import traceback
    traceback.print_exc()
    print(f'Error: {e}')
