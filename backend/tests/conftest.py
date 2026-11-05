import os

import pytest

# A developer's .env may enable the real RAG provider (TUTOR_PROVIDER_MODE=rag), and
# create_app() installs it at import time, ahead of any per-test settings override. Tests
# must never call a real LLM: real environment variables take precedence over .env.
os.environ["TUTOR_PROVIDER_MODE"] = "unconfigured"


@pytest.fixture
def anyio_backend():
    return "asyncio"
