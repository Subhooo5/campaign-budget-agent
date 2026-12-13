import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campaign_agent.io_dataset import load_dataset  # noqa: E402


@pytest.fixture(scope="session")
def ds():
    return load_dataset()
