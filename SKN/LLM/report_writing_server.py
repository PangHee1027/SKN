# 필요한 모듈 / 클래스 / 함수 임포트
import os
from typing import Any
from pydantic import BaseModel, Field
from pydantic_ai import Agent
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
mcp = MCPServer(name="ReportWritingExpert")

class FinalReport(BaseModel) :
    title : str = Field(description = '보고서 제목')
    market_trend : str = Field(description = '시장 트렌드 분석')
    strategic_advice : list[str] = Field(description = '전략적 제언 사항')

report_agent= Agent(
    model = 'openai:gpt-5-nano',
    output_type = FinalReport,
    system_prompt = '당신은 수집된 데이터를 바탕으로 전문적인 기업 분석 보고서를 작성하는 전문가입니다.'
)

# MCP 도구 함수 생성
@mcp.tool()
async def write_final_report(research_data : str) -> dict[str, Any] :
    try :
        result = await report_agent.run(
            user_prompt = f'다음 데이터를 바탕으로 최종 보고서를 마크 다운 형식으로 작성하세요 : {research_data}'
        )

        return {'status' : 'success', 'report' : result.output.model_dump()}

    except Exception as e :
        return {'status' : 'error', 'message' : str(e)}

# 서버 실행
if __name__ == "__main__":
    mcp.run(transport="stdio")