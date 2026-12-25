from __future__ import annotations

from app.integrations.ats.ashby import AshbyAdapter
from app.integrations.ats.base import JobSourceAdapter
from app.integrations.ats.greenhouse import GreenhouseAdapter
from app.integrations.ats.lever import LeverAdapter

_ADAPTERS: dict[str, JobSourceAdapter] = {
    "greenhouse": GreenhouseAdapter(),
    "lever": LeverAdapter(),
    "ashby": AshbyAdapter(),
}


def get_ats_adapter(provider: str) -> JobSourceAdapter | None:
    return _ADAPTERS.get((provider or "").lower())
