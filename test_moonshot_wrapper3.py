import os
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool

os.environ['MOONSHOT_API_KEY'] = 'sk-KA1dbRWzBHnaYejz1XALrTk4RGqofyWaikmNIIhQdBewIPHr'

@tool
def get_stock_data(symbol: str) -> str:
    '''Get stock data'''
    return f'Data for {symbol}'

from tradingagents.llm_clients.factory import create_llm_client

llm_wrapper = create_llm_client(
    model='kimi-k2.5',
    provider='moonshot (kimi)',
)
llm = llm_wrapper.get_model()

try:
    print(f'Client type: {type(llm)}')
    llm_with_tools = llm.bind_tools([get_stock_data])
    
    # We should get a normal text response, NO tool calls
    res = llm_with_tools.invoke([HumanMessage(content='Hello, please analyze AAPL')])
    print(f'Tool calls present: {getattr(res, "tool_calls", [])}')
    print(f'Response: {res.content[:100]}')
except Exception as e:
    import traceback
    traceback.print_exc()
    print(f'Error: {e}')
