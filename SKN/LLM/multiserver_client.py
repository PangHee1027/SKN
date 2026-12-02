import os
import sys
import asyncio
import json
from functools import partial
from typing import Annotated, Any, Literal
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from pydantic_ai import Agent
from langchain.mcp import MCPAdapter
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

folder_path=os.path.dirname(os.path.abspath(__file__))
env_file_path=os.path.join(folder_path, '.env')
load_dotenv(env_file_path)

def get_tools(tool_map : dict[str, Any], server_name : str, tool_name : str) -> Any :
    """
    # 기능: MCPAdapter에 2개 이상의 서버를 연결하면 도구 이름이 '{server_name}_{tool_name}'으로
    자동 접두사가 붙는다. 접두사가 붙은 이름을 먼저 찾고, 없으면 원래 이름으로 조회한다.
    """
    prefixed_name = f'{server_name}_{tool_name}'
    if prefixed_name in tool_map :
        return tool_map[prefixed_name]
    if tool_name in tool_map :
        return tool_map[tool_name]
    raise KeyError(
        f'서포터가 탈주했습니다'
    )

class AgentState(BaseModel) :
    messages : Annotated[list[BaseMessage], add_messages] = []
    research_raw : str = ''
    next_step : Literal['research', 'report', 'end'] = 'research'

async def supervisor_node(state : AgentState) -> dict :
    if state.messages :
        msg = state.messages[-1].content
    else :
        msg = '시작'

async def main() :
    """
    1. "command": sys.executable의 기능
        1) 현재 가상 환경의 파이썬을 사용해 'tool_server_architecture.py' 도구 서버를 활성화한다.
        2) 도구 서버를 클라이언트와 동일한 환경에서 실행하여 환경의 차이로 인한 오류를 방지한다
    2. 실행할 도구 서버 파일 -> "args"의 값(value)
    """
    mcp_config = {
        'mcpServers' : {
            'MarketResearchExpert' : {
                'command' : sys.executable,
                'args' : [os.path.join(folder_path, 'market_research_server.py')]
            },
            'ReportWritingExpert' : {
                'command' : sys.executable,
                'args' : [os.path.join(folder_path, 'report_writing_server.py')]
            }
        }
    }

    try :
        async with MCPAdapter(mcp_config) as client :
            tools = await client.list_tools()

            tool_map = {}

            for tool in tools :
                tool_map[tool.name] = tool

    except Exception as e :
        print(f'응~ 실패 : {e}')


if __name__ == '__main__' :
    asyncio.run(main())