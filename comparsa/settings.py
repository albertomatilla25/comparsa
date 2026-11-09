"""Configuration loading.

Values come from ``config/comparsa.yaml`` (or the file in ``COMPARSA_CONFIG``) and can be
overridden with environment variables:

* ``COMPARSA_PROFILE``   -> backend profile (full | lite | mock)
* ``COMPARSA_DATA_DIR``  -> directory for the SQLite database and subject indexes
* ``COMPARSA_<ROLE>_URL`` / ``COMPARSA_<ROLE>_MODEL`` -> endpoint of a role (LARGE, MEDIUM, SMALL)
* ``COMPARSA_EMBED_URL`` / ``COMPARSA_EMBED_MODEL``   -> embeddings endpoint
* ``COMPARSA_API_KEY``   -> API key sent to every endpoint (local servers ignore it)
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config" / "comparsa.yaml"


@dataclass(frozen=True)
class Endpoint:
    base_url: str
    model: str


@dataclass(frozen=True)
class AgentSpec:
    role: str
    temperature: float
    top_p: float
    max_tokens: int | None = None  # None: no cap, up to the model's context length


@dataclass
class Settings:
    profile: str
    endpoints: dict[str, Endpoint]
    embeddings: Endpoint | None
    agents: dict[str, AgentSpec]
    api_key: str
    request_timeout_s: float
    max_retries: int
    data_dir: Path
    rag: dict[str, Any]
    memory: dict[str, Any]
    course_levels: list[str]
    bloom_levels: list[str]
    material_types: dict[str, str]
    ethics_dimensions: dict[str, str]
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def mock(self) -> bool:
        return self.profile == "mock"

    def endpoint_for(self, agent: str) -> Endpoint:
        return self.endpoints[self.agents[agent].role]

    @property
    def db_path(self) -> Path:
        return self.data_dir / "comparsa.sqlite3"

    @property
    def index_dir(self) -> Path:
        return self.data_dir / "subjects"


def _load_yaml(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def load(config_path: str | Path | None = None) -> Settings:
    path = Path(config_path or os.environ.get("COMPARSA_CONFIG", DEFAULT_CONFIG))
    raw = _load_yaml(path)

    profile = os.environ.get("COMPARSA_PROFILE", raw.get("profile", "mock"))
    if profile not in raw.get("profiles", {}):
        raise ValueError(f"Unknown profile '{profile}'. Available: {list(raw['profiles'])}")
    prof = raw["profiles"][profile]

    endpoints: dict[str, Endpoint] = {}
    for role, ep in (prof.get("endpoints") or {}).items():
        env = role.upper()
        endpoints[role] = Endpoint(
            base_url=os.environ.get(f"COMPARSA_{env}_URL", ep["base_url"]),
            model=os.environ.get(f"COMPARSA_{env}_MODEL", ep["model"]),
        )

    emb = prof.get("embeddings") or {}
    embeddings = None
    if emb:
        embeddings = Endpoint(
            base_url=os.environ.get("COMPARSA_EMBED_URL", emb["base_url"]),
            model=os.environ.get("COMPARSA_EMBED_MODEL", emb["model"]),
        )

    agents = {name: AgentSpec(**spec) for name, spec in raw["agents"].items()}
    if profile != "mock":
        missing = {a.role for a in agents.values()} - set(endpoints)
        if missing:
            raise ValueError(f"Profile '{profile}' lacks endpoints for roles: {sorted(missing)}")

    data_dir = Path(os.environ.get("COMPARSA_DATA_DIR", raw.get("paths", {}).get("data_dir", "data")))
    if not data_dir.is_absolute():
        data_dir = ROOT / data_dir

    return Settings(
        profile=profile,
        endpoints=endpoints,
        embeddings=embeddings,
        agents=agents,
        api_key=os.environ.get("COMPARSA_API_KEY", "comparsa-local"),
        request_timeout_s=float(raw.get("request_timeout_s", 300)),
        max_retries=int(raw.get("max_retries", 2)),
        data_dir=data_dir,
        rag=raw.get("rag", {}),
        memory=raw.get("memory", {}),
        course_levels=list(raw.get("course_levels", [])),
        bloom_levels=list(raw.get("bloom_levels", [])),
        material_types=dict(raw.get("material_types", {})),
        ethics_dimensions=dict(raw.get("ethics_dimensions", {})),
        raw=raw,
    )


@lru_cache(maxsize=1)
def get() -> Settings:
    return load()


def reset() -> None:
    """Forget the cached settings (used by tests after changing environment variables)."""
    get.cache_clear()
