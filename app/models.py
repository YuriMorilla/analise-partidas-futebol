import os

from dotenv import load_dotenv
from httpx import RequestError
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI
from ollama import ResponseError
from openai import OpenAIError


load_dotenv()

MODEL_ERRORS = (OpenAIError, ResponseError, RequestError, ConnectionError)


def openai_model_name() -> str:
    return os.getenv("OPENAI_MODEL", "").strip() or "gpt-6.1-terra"


def model_provider() -> str | None:
    if os.getenv("OLLAMA_MODEL", "").strip():
        return "ollama"
    if os.getenv("OPENAI_API_KEY", "").strip():
        return "openai"
    return None


def ollama_model() -> ChatOllama:
    return ChatOllama(
        model=os.environ["OLLAMA_MODEL"].strip(),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
        reasoning=False,
        temperature=0,
        num_ctx=8192,
        num_predict=400,
        client_kwargs={"timeout": 120},
    )


def agent_model() -> ChatOllama | ChatOpenAI:
    if model_provider() == "ollama":
        return ollama_model()
    return ChatOpenAI(
        model=openai_model_name(), use_responses_api=True, store=False, timeout=40, max_retries=1,
    )
