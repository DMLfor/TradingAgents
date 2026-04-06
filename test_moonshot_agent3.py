import os
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from langchain_core.tools import tool

os.environ['MOONSHOT_API_KEY'] = 'sk-KA1dbRWzBHnaYejz1XALrTk4RGqofyWaikmNIIhQdBewIPHr'

@tool
def get_stock_data(symbol: str) -> str:
    '''Get stock data'''
    return f'Data for {symbol}'

@tool
def get_indicators(symbol: str, indicator: str) -> str:
    '''Get indicators'''
    return f'Indicator {indicator} for {symbol}'

from tradingagents.llm_clients.factory import create_llm_client

llm_client = create_llm_client(
    model='kimi-k2.5',
    provider='moonshot (kimi)',
)
llm = llm_client.get_llm()
llm_with_tools = llm.bind_tools([get_stock_data, get_indicators])

try:
    print('Step 1: Simulating multi-turn conversation with tool history...')
    
    ai_msg = AIMessage(
        content='',
        tool_calls=[
            {'name': 'get_stock_data', 'args': {'symbol': 'AAPL'}, 'id': 'call_1'},
            {'name': 'get_indicators', 'args': {'symbol': 'AAPL', 'indicator': 'macd'}, 'id': 'call_2'}
        ],
        additional_kwargs={'reasoning_content': '思考中'}
    )
    
    messages = [
        HumanMessage(content='First get stock data for AAPL, then get macds indicator'),
        ai_msg,
        ToolMessage(content='Data for AAPL: ', tool_call_id='call_1', name='get_stock_data'),
        ToolMessage(content='Data for macd: 0.5', tool_call_id='call_2', name='get_indicators'),
    ]
    
    res2 = llm_with_tools.invoke(messages)
    print(f'Final response: {res2.content}')
        
except Exception as e:
    import traceback
    traceback.print_exc()
    print(f'Error: {e}')
