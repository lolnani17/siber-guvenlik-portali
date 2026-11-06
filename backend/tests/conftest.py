import os

import pytest

# A developer's .env may enable the real RAG provider (TUTOR_PROVIDER_MODE=rag), and
# create_app() installs it at import time, ahead of any per-test settings override. Tests
# must never call a real LLM: real environment variables take precedence over .env.
os.environ["TUTOR_PROVIDER_MODE"] = "unconfigured"
# LiteLLM loads .env into the process environment on import unless told otherwise, which would
# hand even Settings(_env_file=None) the developer's real key and fallback models.
os.environ["LITELLM_MODE"] = "PRODUCTION"


@pytest.fixture
def anyio_backend():
    return "asyncio"
