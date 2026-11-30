import os
import asyncio
import json
import sys
from typing import Any
from langchain.mcp import MCPAdapter

folder_path = os.path.dirname(os.path.abspath(__file__))

def parse_tool_response(response: Any) -> dict[str, Any]:
    # MCP 도구 호출 결과 -> dict
    if isinstance(response, dict):
        return response

    # MCP 도구 호출 결과 -> 리스트 -> [{'type': 'text', 'text': '...'}] 형태
    if isinstance(response, list):

        # 1. 추출한 텍스트를 순서대로 담을 빈 리스트 생성
        text_parts = []

        # 2. response 리스트 안에 들어 있는 요소 순회
        for item in response:
            # 3. 꺼낸 요소(item)가 딕셔너리(dict) 자료형인지 확인하고,
            # 동시에 딕셔너리 안의 "type" 키 값이 "text"인지 검사
            if isinstance(item, dict) and item.get("type") == "text":
                # 4. 조건이 참(True)일 때만 "text" 키에 해당하는 문자열 추출
                # 만약 "text" 키가 없으면 오류 대신 빈 문자열 "" 반환 처리
                text_value = item.get("text", "")

                # 5. 추출한 텍스트 -> text_parts 리스트 추가
                text_parts.append(text_value)

        # 6. text_parts 리스트의 모든 문자열 병합
        raw_text = "".join(text_parts)

        if raw_text:
            # json 문자열 -> dict 자료형 변환
            return json.loads(raw_text)
        else:
            return {"error": "빈 응답을 수신했습니다."}

    # MCP 도구 호출 결과 -> json 문자열 -> dict 자료형 변환
    if isinstance(response, str):
        return json.loads(response)

    # 모든 경우를 만족하지 않는 경우
    return {"error": "지원하지 않는 응답 형식입니다"}

async def main():
    """
    1. 기능
        1) client 생성
        2) 도구 서버('GreetingServer')를 실행 및 관리하고, 해당 서버가 제공하는 도구를 
        원격으로 호출하여 인사 메시지를 요청한 뒤 응답을 받아 처리한다.
    2. "command": sys.executable의 기능
        1) 현재 가상 환경의 파이썬을 사용해 'tool_server_architecture.py' 도구 서버를 활성화한다. 
        2) 도구 서버를 클라이언트와 동일한 환경에서 실행하여 환경의 차이로 인한 오류를 방지한다.
    3. 실행할 도구 서버 파일의 경로 -> "args" 키의 값
    """

    # client 생성 시 필요한 입력값 설정 -> dict 자료형 -> {'mcpServers': {'GreetingServer': {}}}
    config = {
        'mcpServers': {
            'GreetingServer': {
                "command": sys.executable,
                "args": [os.path.join(folder_path, "tool_server_architecture.py")],
            }
        }
    }

    try :
        async with MCPAdapter(config) as client :
            tools = await client.list_tools()

            if not tools :
                print('서버가 도구를 안 주는데요')

            greeting_tool = tools[0]

            input_data = {'input_data' : {'name' : '레스트풀 파크', 'language' : '한국어'}}

            raw_response = await greeting_tool.ainvoke(input_data)

            response_data = parse_tool_response(raw_response)

            if 'result' in response_data :
                print(response_data['result']['greeting'])
            else :
                print(response_data['error'])

    except Exception as e :
        print(f'에러가 발생했다 애송아 : {e}')

if __name__ == '__main__' :
    asyncio.run(main())