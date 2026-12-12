"""Monitoring configuration (config/aura.json)."""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .security import validate_url


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IgnoreRule(Strict):
    rule: str
    page: str = "*"
    reason: str = Field(min_length=3)
    until: date | None = None


class Target(Strict):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,40}$")
    name: str
    kind: Literal["demo", "live"] = "live"
    url: str = ""
    url_env: str = ""
    fixture_dir: str = ""
    authorized: bool = False
    wait_until_deployed: bool = False
    max_pages: int = Field(default=6, ge=1, le=30)
    exclude_paths: list[str] = Field(default_factory=list)
    mask_selectors: list[str] = Field(default_factory=list)
    lighthouse_pages: int = Field(default=1, ge=0, le=5)
    max_seconds: int = Field(default=900, ge=30, le=3000)
    lighthouse_runs: int = Field(default=3, ge=1, le=5)
    create_issues: bool = True
    ignore: list[IgnoreRule] = Field(default_factory=list)

    @model_validator(mode="after")
    def check(self) -> Target:
        if self.kind == "demo":
            if not self.fixture_dir:
                raise ValueError(f"demo target {self.id} needs fixture_dir")
            self.create_issues = False  # deliberate faults must never open issues
        else:
            if not (self.url or self.url_env):
                raise ValueError(f"live target {self.id} needs url or url_env")
            if not self.authorized:
                raise ValueError(f"target {self.id}: set authorized=true only for sites you may test")
        return self

    def resolved_url(self) -> str:
        url = (os.environ.get(self.url_env, "") if self.url_env else "") or self.url
        if not url:
            return ""
        validate_url(url)
        return url if url.endswith(("/", ".html")) else url + "/"


class Thresholds(Strict):
    visual_change_ratio: float = Field(default=0.02, ge=0, le=1)
    performance_drop: int = Field(default=10, ge=1, le=100)
    lcp_ms: int = 4000
    cls: float = 0.25
    tbt_ms: int = 600
    tls_expiry_days: int = 14


class AIConfig(Strict):
    enabled: bool = True
    base_url: str = "https://api.z.ai/api/paas/v4"
    model: str = "glm-4.7-flash"
    fallback_models: list[str] = Field(default_factory=lambda: ["glm-4.5-flash"], max_length=3)
    max_calls_per_run: int = Field(default=12, ge=0, le=100)
    min_interval_seconds: float = Field(default=3.0, ge=0)
    timeout_seconds: float = Field(default=120.0, gt=0)
    max_retries: int = Field(default=2, ge=0, le=5)


class Config(Strict):
    targets: list[Target]
    thresholds: Thresholds = Field(default_factory=Thresholds)
    ai: AIConfig = Field(default_factory=AIConfig)
    history_limit: int = Field(default=90, ge=2, le=1000)

    @model_validator(mode="after")
    def unique_ids(self) -> Config:
        ids = [t.id for t in self.targets]
        if len(ids) != len(set(ids)):
            raise ValueError("target ids must be unique")
        return self


def load_config(path: Path) -> Config:
    config = Config.model_validate(json.loads(path.read_text(encoding="utf-8")))
    config.ai.base_url = os.environ.get("ZAI_BASE_URL") or config.ai.base_url
    config.ai.model = os.environ.get("ZAI_MODEL") or config.ai.model
    return config
