from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/config.py -> backend/app -> backend -> repo root
REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(REPO_ROOT / ".env"), extra="ignore")

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/semantic_eval"
    test_database_url: str | None = None

    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dim: int = 384
    embedding_device: str = "cpu"
    embedding_batch_size: int = 64

    chunk_tokens: int = 256
    chunk_overlap: int = 32

    gold_query_limit: int = 300
    shift_batch_size: int = 25000

    # None => round(sqrt(rows)) at index-creation time.
    ivfflat_lists: int | None = None
    ivfflat_probes: int = 10

    recall_alert_threshold: float = 0.85
    mrr_drop_alert: float = 0.05
    dup_threshold_floor: float = 0.90
    stale_alert_min: int = 5

    umap_fit_sample: int = 8000
    umap_batch_sample: int = 2000

    seed: int = 42
    env: str = "dev"

    @property
    def data_dir(self) -> Path:
        return REPO_ROOT / "data"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"


settings = Settings()
