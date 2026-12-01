# 필요한 모듈 / 클래스 / 함수 임포트
import os
from typing import Any
from pydantic import BaseModel, Field
from mcp.server.mcpserver import MCPServer
from langchain_tavily import TavilySearch
from dotenv import load_dotenv

# 실행 파일 위치 기준으로 .env 파일의 절대 경로 설정 -> API Key 가져오기

## 실행 파일 위치 기준으로 폴더 경로 생성
# print(f'현재 실행 파일의 전체 주소(경로): \n{os.path.abspath(__file__)}')
folder_path=os.path.dirname(os.path.abspath(__file__))
# print(f'현재 실행 파일의 폴더 경로: {folder_path}')
env_file_path=os.path.join(folder_path, '.env')
# print(f'.env 파일의 경로: {env_file_path}')
load_dotenv(env_file_path)

# MCPServer 클래스 호출 -> 도구 서버 생성
mcp = MCPServer(name="MarketResearchExpert")

# 도구 함수의 입력 데이터에 사용할 전용 자료형 설정
class ResearchInput(BaseModel): 
    topic: str = Field(description="조사할 시장 또는 주제")

# 검색 도구 생성 -> TavilySearch API 호출
# 검색 시 주제와 관련성이 가장 높은 결과 3개만 가져오도록 설정
tavily = TavilySearch(max_results=3)

# MCP 도구 함수 생성
@mcp.tool()
def conduct_market_research(input_data: ResearchInput) -> dict[str, Any]:
    """
    기능: 사용자가 요청한 주제에 대해서 TavilySearch API를 사용하여 정보를 수집하고 가공하여,
    에이전트가 읽기 좋은 구조로 변환된 데이터를 반환합니다.
    """

    # try ... except 구문 작성
    try:
        # 웹 검색 실행 -> 입력 데이터 -> 검색 주제(topic) 추출
        user_query=input_data.topic
        raw_results = tavily.invoke(user_query)

        # 수집된 데이터(dict) 전처리 -> 데이터 가공 -> 에이전트가 읽기 좋은 구조로 변환

        ## 'results' 키 추출 
        if isinstance(raw_results, dict):
            raw_items = raw_results.get("results", [])
        else:
            raw_items=[]

        ## results -> 검색 결과 -> [{첫번째 검색 결과}, {두번째 검색 결과}, {세번째 검색 결과}] -> 전처리
        ### 처리 결과 저장 할 빈 리스트 생성
        processed=[]
        for item in raw_items:
            if isinstance(item, dict):
                processed.append(
                    {"source":item.get("url"), "content":item.get("content")}
                )

        return {"status": "success", "data": processed}

    except Exception as e:
        return {"status": "error", "message": {str(e)}}      

# 서버 실행
if __name__ == "__main__":
    mcp.run(transport="stdio")