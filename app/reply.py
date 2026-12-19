"""What a bot returns for one question."""
from dataclasses import dataclass, field


@dataclass
class Reply:
    text: str
    source: str | None = None
    products: list[dict] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    steps: list[dict] = field(default_factory=list)
