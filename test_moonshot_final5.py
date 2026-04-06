import os
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from langchain_core.tools import tool

os.environ['MOONSHOT_API_KEY'] = 'sk-KA1dbRWzBHnaYejz1XALrTk4RGqofyWaikmNIIhQdBewIPHr'

@tool
def get_stock_data(symbol: str) -> str:
    '''Get stock data'''
    return f'Data for {symbol}'

from tradingagents.llm_clients.factory import create_llm_client

llm_client = create_llm_client(
    model='moonshot-v1-32k',
    provider='moonshot (kimi)',
)
llm = llm_client.get_llm()
llm_with_tools = llm.bind_tools([get_stock_data])

try:
    print('Step 1: Asking model to use tool...')
    res1 = llm_with_tools.invoke([HumanMessage(content='Use the tool to get stock data for AAPL')])
    print(f'Tool calls received: {res1.tool_calls}')
    
    if res1.tool_calls:
        print('Step 2: Simulating multi-turn conversation with tool history...')
        tool_call_id = res1.tool_calls[0]['id']
        
        # This is where Moonshot previously crashed because res1 didn\'t have reasoning_content
        messages = [
            HumanMessage(content='Use the tool to get stock data for AAPL'),
            res1,
            ToolMessage(content='Data for AAPL: ', tool_call_id=tool_call_id),
            HumanMessage(content='What was the price?')
        ]
        
        res2 = llm_with_tools.invoke(messages)
        print(f'Success! Final response: {res2.content}')
        
except Exception as e:
    import traceback
    traceback.print_exc()
    print(f'Error: {e}')
