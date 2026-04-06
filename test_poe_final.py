import os
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import tool

os.environ['POE_API_KEY'] = 'sk-poe-EqPAvDohzxmG-w_QTMyU6Y4RKaM5yXrFzpbRlt0N_tI'

@tool
def get_stock_data(symbol: str) -> str:
    '''Get stock data'''
    return f'Data for {symbol}'

from tradingagents.llm_clients.openai_client import UnifiedChatOpenAI

llm = UnifiedChatOpenAI(
    model='Claude-3.5-Sonnet-200k',
    api_key=os.environ['POE_API_KEY'],
    base_url='https://api.poe.com/v1',
)

try:
    print('Testing tools binding with system prompt...')
    llm_with_tools = llm.bind_tools([get_stock_data])
    prompt = ChatPromptTemplate.from_messages([
        ('system', 'You are a helpful AI assistant.'),
        MessagesPlaceholder(variable_name='messages'),
    ])
    chain = prompt | llm_with_tools
    res = chain.invoke({'messages': [HumanMessage(content='Get stock data for AAPL')]})
    print(f'Tools call success. Tool calls: {res.tool_calls}')
except Exception as e:
    import traceback
    traceback.print_exc()
    print(f'Error: {e}')
