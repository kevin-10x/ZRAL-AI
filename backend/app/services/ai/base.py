from collections.abc import Mapping
from typing import Any, Protocol


class AIProvider(Protocol):
    model_name: str

    async def generate_structured(self, *, system_prompt: str, user_prompt: str) -> Mapping[str, Any]:
        """Generate a JSON-compatible structured response."""
