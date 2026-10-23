from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://arxiv:arxiv@localhost:5432/arxiv"

    categories: list[str] = ["cs.IR", "cs.CL"]
    request_delay_s: float = 3.0

    data_dir: Path = Path("data")
    max_attempts: int = 3
    chunk_words: int = 190
    chunk_overlap_words: int = 40
    embed_model: str = "BAAI/bge-small-en-v1.5"
    embed_batch_size: int = 32
    rerank_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    groq_api_key: str = ""
    llm_model: str = "openai/gpt-oss-120b"
    grader_model: str = "openai/gpt-oss-20b"
    judge_model: str = "openai/gpt-oss-120b"
    max_retries: int = 2
    use_planner: bool = True
    max_chunks_per_paper: int = 0


settings = Settings()