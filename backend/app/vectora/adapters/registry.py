"""Adapter registry (order matters: geography first so codes can be resolved)."""

from __future__ import annotations

from vectora.adapters.base import SourceAdapter
from vectora.adapters.fingertips import FingertipsAdapter
from vectora.adapters.ons_geography import ONSGeographyAdapter
from vectora.adapters.ons_population import ONSPopulationAdapter
from vectora.adapters.phs_scotland import PHSScotlandAdapter
from vectora.adapters.statswales import StatsWalesAdapter
from vectora.adapters.worldbank import WorldBankAdapter


def all_adapters() -> list[SourceAdapter]:
    return [
        ONSGeographyAdapter(),
        FingertipsAdapter(),
        ONSPopulationAdapter(),
        PHSScotlandAdapter(),
        StatsWalesAdapter(),
        WorldBankAdapter(),
    ]


def get_adapter(source_id: str) -> SourceAdapter:
    for adapter in all_adapters():
        if adapter.source_id == source_id:
            return adapter
    raise KeyError(source_id)
