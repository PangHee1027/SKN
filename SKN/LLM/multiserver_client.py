# supervisor → research → supervisor → report → END

# 필요한 라이브러리 / 모듈 / 클래스 / 함수 임포트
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


# 실행 파일 폴더 경로 가져오기
folder_path = os.path.dirname(os.path.abspath(__file__))


# OpenAI API key 가져오기
env_file_path = os.path.join(folder_path, ".env")
load_dotenv(env_file_path)


# MCP 도구 호출 결과(리스트)를 파이썬 딕셔너리로 변환하는 도구 함수 정의
def parse_tool_response(response: Any) -> dict[str, Any]:
    """
    # 기능: MCPAdapter가 반환하는 결과값(리스트([{'type': 'text', 'text': '...'}]),
    를 안전하게 파이썬 딕셔너리로 변환한다.
    """  

    if isinstance(response, list):
        text_parts = []
        for item in response:
            if isinstance(item, dict) and item.get("type") == "text":
                text_value = item.get("text", "")
                text_parts.append(text_value)

        raw_text = "".join(text_parts)
        if not raw_text:
            return {"status": "error", "message": "빈 응답을 수신했습니다."}
        
        return json.loads(raw_text)


# 다중 MCP 서버 환경에서 접두사({서버키}_{도구명})를 안전하게 처리하여 도구를 찾는 함수
def get_tool(tool_map: dict[str, Any], server_name: str, tool_name: str) -> Any:
    """
    # 기능: MCPAdapter에 2개 이상의 서버를 연결하면 도구 이름이 '{server_name}_{tool_name}'으로
    자동 접두사가 붙는다. 접두사가 붙은 이름을 먼저 찾고, 없으면 원래 이름으로 조회한다.
    """
    prefixed_name = f"{server_name}_{tool_name}"
    if prefixed_name in tool_map:
        return tool_map[prefixed_name]
    if tool_name in tool_map:
        return tool_map[tool_name]
    raise KeyError(
        f"도구를 찾을 수 없습니다: '{prefixed_name}' 또는 '{tool_name}'. "
        f"현재 로드된 도구 목록: {list(tool_map.keys())}"
    )


# 그래프 상태 정의
class AgentState(BaseModel):
    # 대화 메시지 누적 기능
    messages: Annotated[list[BaseMessage], add_messages] = []
    # 검색 결과값 저장
    research_raw: str = ""
    # 다음 단계 지정 -> Literal 클래스 -> 특정 몇 가지 값만 지정 -> 지정된 경우 중 하나의 값만 허용
    next_step: Literal["research", "report", "end"] = "research"


# Supervisor 에이전트 LLM의 출력 형식 설정
class RouteResponse(BaseModel):
    next_action: Literal["research", "report"] = Field(description="다음에 수행할 작업 노드")
    reasoning: str = Field(description="이 노드를 선택한 이유")


# PydanticAI 기반 Supervisor 에이전트 설정
router_agent = Agent(
    model="openai:gpt-5-nano",
    output_type=RouteResponse,
    system_prompt=(
        "당신은 시장 조사 워크플로우를 관리하는 감독관입니다. "
        "1. 조사가 필요하면 'research'를 선택하세요. "
        "2. 조사 데이터가 충분하면 'report'를 선택하세요. "
    ),
)


# LangGraph 노드 함수 정의

##  supervisor_node 정의: PydanticAI Agent를 사용하여 다음 단계를 결정
async def supervisor_node(state: AgentState):
    print("[Node: Supervisor] PydanticAI가 워크플로우를 분석 중...")
    print('-'*80)

    # 사용자 질문 추출
    if state.messages:
        last_msg = state.messages[-1].content
    else:
        last_msg = "시작"

    # 사용자 프롬프트 작성
    prompt = f"사용자 질문: {last_msg}\n현재 수집 데이터 유무: {bool(state.research_raw)}"

    # PydanticAI Agent 실행 (Reasoning Routing)
    result = await router_agent.run(user_prompt=prompt)

    print(f"AI 판단: {result.output.next_action} (이유: {result.output.reasoning})")
    print('-'*80)
    # 함수의 결과 출력(return) -> dict
    return {"next_step": result.output.next_action}


# 검색 노드 정의
async def research_node(state: AgentState, tool_map: dict[str, Any]):
    print("[Node: Research] MCP MarketResearchExpert 서버 호출 중...")
    print('-'*80)

    # 다중 서버 접두사가 적용된 검색 도구 안전 추출
    research_tool = get_tool(tool_map, "MarketResearchExpert", "conduct_market_research")

    # 사용자 질문 추출
    query = state.messages[-1].content

    # 검색 도구 비동기 실행
    raw_response = await research_tool.ainvoke({"input_data": {"topic": query}})

    # 검색 도구 실행 결과 -> JSON 데이터만 파싱하여 다음 노드에 전달
    parsed_data = parse_tool_response(raw_response)
    clean_research_json = json.dumps(parsed_data, ensure_ascii=False)
    # 함수의 결과 출력(return) -> dict
    return {"research_raw": clean_research_json}


# 보고서 생성 노드 정의
async def report_node(state: AgentState, tool_map: dict[str, Any]):
    print("[Node: Report] MCP ReportWritingExpert 서버 호출 및 최종 보고서 생성...")
    print('-'*80)

    # 다중 서버 접두사가 적용된 최종 보고서 작성 도구 안전 추출
    report_tool = get_tool(tool_map, "ReportWritingExpert", "write_final_report")

    # 최종 보고서 작성 도구 비동기 실행
    raw_response = await report_tool.ainvoke({"research_data": state.research_raw})

    try:
        # 최종 보고서 작성 도구 실행 결과 -> 딕셔너리로 변환
        data = parse_tool_response(raw_response)

        # 보고서 본문 내용 추출
        if data.get("status") == "success":
            r = data["report"]
            report_md = (
                f"# {r['title']}\n\n"
                f"## 시장 트렌드\n{r['market_trend']}\n\n"
                f"## 전략적 제언\n" + "\n".join(r["strategic_advice"])
            )
            # 함수의 결과 출력(return) -> dict 자료형
            return {"messages": [AIMessage(content=report_md)], "next_step": "end"}
        else:
            error_msg = data.get("message", "알 수 없는 서버 오류")
            print(f"[Report Node] 서버 측 오류 메시지: {error_msg}")
            print('-'*80)
            return {
                "messages": [AIMessage(content=f"보고서 생성 실패: {error_msg}")],
                "next_step": "end",
            }
    # 포괄적 예외 처리
    except Exception as e:
        print(f"[Report Node] 치명적 런타임 오류 발생: {e}")
        return {
            "messages": [AIMessage(content=f"시스템 런타임 오류가 발생했습니다: {e}")],
            "next_step": "end",
        }


# 라우팅 함수 정의
def route_next_step(state: AgentState) -> str:
    """
    # 기능: Supervisor 노드가 결정한 state.next_step 값에 따라
    다음에 실행할 노드 이름을 반환
    """
    if state.next_step == "research":
        return "research"
    elif state.next_step == "report":
        return "report"
    else:
        return END


# 메인 함수 정의
async def main():
    # client 생성 시 필요한 입력값 설정 -> MCPAdapter 표준 설정 구조: 최상위 키로 "mcpServers" 사용
    mcp_config = {
        "mcpServers": {
            "MarketResearchExpert": {
                "command": sys.executable,
                "args": [os.path.join(folder_path, "market_research_server.py")],
            },
            "ReportWritingExpert": {
                "command": sys.executable,
                "args": [os.path.join(folder_path, "report_writing_server.py")],
            },
        }
    }

    # try ... except 구문 작성
    try:
        # async with 구문 -> MCPAdapter 클래스 호출 -> client 생성
        async with MCPAdapter(mcp_config) as client:

            # 도구 목록(list) 생성
            tools = await client.list_tools()

        print(f"도구 목록:\n{tools}\n")

        # 도구 목록 -> 도구의 이름을 '키(Key)'로, 도구 자체(tool)를 '값(Value)'으로 하는 도구 목록 사전(딕셔너리) 생성

        ## 도구들을 담을 빈 딕셔너리 생성
        tool_map = {}

        ## tools 리스트에서 도구를 하나씩 꺼내면서 반복합니다.
        for tool in tools:
            ### 도구의 이름(tool.name)을 '키(Key)'로, 도구 자체(tool)를 '값(Value)'으로 딕셔너리에 저장합니다.
            tool_map[tool.name] = tool

        print(f"도구 목록 사전 키(실제 등록된 도구명): {list(tool_map.keys())}")
        print('-'*80)
        print(f"{len(tools)}개의 MCP 전문가 도구 로드 완료.")
    except Exception as e:
        print(f"MCP 연결 실패: {e}")
        return

    # 그래프 구성
    ## StateGraph 클래스 호출, 그래프 생성
    workflow = StateGraph(AgentState)

    ## 그래프: 노드 추가
    workflow.add_node("supervisor", supervisor_node)
    workflow.add_node("research", partial(research_node, tool_map=tool_map))
    workflow.add_node("report", partial(report_node, tool_map=tool_map))

    ## 그래프: 시작점 설정
    workflow.set_entry_point("supervisor")

    # 그래프: 조건부 엣지 연결
    workflow.add_conditional_edges(
        "supervisor",
        route_next_step,
        {
            "research": "research",
            "report": "report",
            END: END,
        },
    )
    # 그래프: 일반 엣지 연결
    workflow.add_edge("research", "supervisor")
    workflow.add_edge("report", END)

    # 모든 상태 변화를 저장할 DB 파일 경로 설정
    db_file = os.path.join(folder_path, "mcp_multi_agent.sqlite")

    # async with 구문을 사용하여 AsyncSqliteSaver 비동기 체크포인터 생성
    async with AsyncSqliteSaver.from_conn_string(db_file) as memory:
        # 그래프 컴파일 -> 그래프와 체크포인터 연결
        agent = workflow.compile(checkpointer=memory)

        # 사용자와의 대화 로직
        while True:
            # 사용자 입력 생성
            user_input = input("\n사용자 (종료하려면 'exit'): ").strip()

            # 사용자 입력 -> 종료 조건 -> 종료
            if user_input.lower() == 'exit':
                print("시스템을 종료합니다.")
                break
            # 초기 상태 생성
            initial_state=[HumanMessage(content=user_input)]

            # 사용자 고유 아이디 생성 및 실행 환경 설정
            # 구성원의 고유 식별 정보(사번/이메일)를 사용하여 여러 사용자 또는 대화를 관리할 수 있음
            emp_id = "yb@aicompany.com"
            print(f"대화 ID: {emp_id}")
            config = {"configurable": {"thread_id": emp_id}}

            # 애플리케이션 실행
            try:
                # agent 실행 -> 비동기 ainvoke 호출 -> 최종 상태 생성
                final_state = await agent.ainvoke(
                    {
                        "messages": [HumanMessage(content=user_input)],
                        "research_raw": ""
                    },
                    config=config,
                )
                # 가장 최신의 메시지(AIMessage)를 추출하여 보고서 출력
                final_report = final_state["messages"][-1].content
                print(f"\nAI 분석 결과:\n{final_report}")
            except Exception as e:
                print(f"시스템 오류: {e}")


# 메인 함수 실행
if __name__ == "__main__":
    asyncio.run(main())