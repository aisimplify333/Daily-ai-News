"""Offline fixtures must not consume the running episode's saved checkpoints."""
import pytest


@pytest.fixture(autouse=True)
def isolate_live_recovery(monkeypatch):
    # Individual recovery tests install their own fixtures after this boundary.
    # Production environment remains intact outside the pytest process.
    monkeypatch.delenv('EPISODE_RECOVERY_DIR', raising=False)
    monkeypatch.delenv('RESEARCH_RECOVERY_REPORT', raising=False)
