from __future__ import annotations

from configs.settings import settings
from src.graph.state import AgentState
from src.schemas.query import ParsedQuery
from src.utils.llm_factory import get_async_openai_client, load_prompts


async def parse_query_node(state: AgentState) -> dict:
    client = get_async_openai_client()
    prompts = load_prompts()

    user_input = (
        f"질문: {state['user_query']}\n"
        f"사용자 지정 지역: {state.get('user_region') or '없음'}\n"
        f"사용자 지정 시설: {state.get('user_facility') or '없음'}"
    )

    model_name = getattr(settings, "finetuned_parser_model", settings.base_llm_model)
    completion = await client.beta.chat.completions.parse(
        model=model_name,
        messages=[
            {"role": "system", "content": prompts.get("parse_prompt", "")},
            {"role": "user", "content": user_input},
        ],
        response_format=ParsedQuery,
    )
    parsed: ParsedQuery = completion.choices[0].message.parsed

    if state.get("user_region"):
        parsed.region = state["user_region"]
    if state.get("user_facility"):
        parsed.facility = state["user_facility"]

    search_terms = " ".join(
        [parsed.item, parsed.material, parsed.condition, *parsed.search_keywords]
    ).strip()
    return {
        "parsed_query": parsed,
        "search_query": search_terms or state["user_query"],
    }