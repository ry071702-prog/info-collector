"""Shared pytest fixtures and configuration."""
from __future__ import annotations
import os
import shutil
import tempfile
from pathlib import Path
from datetime import datetime
import json
import pytest


@pytest.hookimpl(trylast=True)
def pytest_configure(config: pytest.Config) -> None:
    # 収集時の import で logger.get() が走るため、fixture 開始前に切り替える
    from src import logger

    log_dir = Path(tempfile.mkdtemp(prefix="pytest-logs-"))
    config.add_cleanup(lambda: shutil.rmtree(log_dir, ignore_errors=True))
    patch = pytest.MonkeyPatch()
    config.add_cleanup(patch.undo)
    patch.setattr(logger, "logs_dir", lambda: log_dir)
    patch.setattr(logger, "_initialized", False)
    logger.setup()
    config.add_cleanup(logger.logger.remove)


@pytest.fixture
def tmp_cache_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Provide a temporary cache directory and patch config.cache_dir()."""
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    monkeypatch.setenv("DATA_DIR", str(tmp_path.parent))

    def mock_cache_dir():
        return cache_dir

    import src.config
    monkeypatch.setattr(src.config, "cache_dir", mock_cache_dir)
    return cache_dir


@pytest.fixture
def sample_dedup_cache(tmp_cache_dir: Path) -> Path:
    """Create a sample dedup cache file."""
    cache_file = tmp_cache_dir / "dedup_keys.json"
    data = {
        "old_key_1": datetime(2026, 5, 4, 10, 0, 0).isoformat(),
        "old_key_2": datetime(2026, 5, 5, 10, 0, 0).isoformat(),
        "recent_key_1": datetime(2026, 5, 10, 10, 0, 0).isoformat(),
    }
    cache_file.write_text(json.dumps(data), encoding="utf-8")
    return cache_file
