from langchain_openai import ChatOpenAI

def model_init(base_url, api_key) -> ChatOpenAI:
    return ChatOpenAI(
        base_url=base_url,
        api_key=api_key,
    )
