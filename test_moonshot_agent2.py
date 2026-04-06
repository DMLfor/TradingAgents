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
    print('Step 1: Asking model to use multiple tools...')
    res1 = llm_with_tools.invoke([HumanMessage(content='First get stock data for AAPL, then get macds indicator')])
    print(f'Tool calls received: {res1.tool_calls}')
    
    if res1.tool_calls:
        print('Step 2: Simulating multi-turn conversation with tool history...')
        
        messages = [
            HumanMessage(content='First get stock data for AAPL, then get macds indicator'),
            res1,
        ]
        
        # Add a tool message for EACH tool call
        for tc in res1.tool_calls:
            messages.append(
                ToolMessage(content=f'Data for {tc["name"]}', tool_call_id=tc["id"], name=tc["name"])
            )
            
        res2 = llm_with_tools.invoke(messages)
        print(f'Step 2 Tool calls: {res2.tool_calls}')
        print(f'Step 2 Final response: {res2.content}')
        
except Exception as e:
    import traceback
    traceback.print_exc()
    print(f'Error: {e}')
