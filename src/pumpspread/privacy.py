import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass, field

KEY_BYTES = 32
IDENTIFIERS = re.compile(
    r"\d{3}[.\s]?\d{3}[.\s]?\d{3}[-\s]?\d{2}"
    r"|[0-9A-Z]{2}\.?[0-9A-Z]{3}\.?[0-9A-Z]{3}/[0-9A-Z]{4}-?\d{2}"
    r"|(?<![0-9A-Z])(?:CNPJ[\W_]*)?(?=(?:[./\s-]?[A-Z]){0,11}[./\s-]?\d)"
    r"[0-9A-Z]{2}[./\s-]?[0-9A-Z]{3}[./\s-]?[0-9A-Z]{3}[./\s-]?[0-9A-Z]{4}[./\s-]?\d{2}"
    r"(?![0-9A-Z])",
    re.ASCII | re.IGNORECASE,
)


def contains_identifier(text: str) -> bool:
    return IDENTIFIERS.search(text) is not None


@dataclass(frozen=True)
class StationKey:
    secret: bytes = field(repr=False)

    def __post_init__(self) -> None:
        if len(self.secret) != KEY_BYTES:
            raise ValueError("invalid station key")

    @classmethod
    def random(cls) -> "StationKey":
        return cls(secrets.token_bytes(KEY_BYTES))

    def code(self, cnpj: str) -> int:
        digest = hmac.digest(self.secret, cnpj.encode(), hashlib.sha256)
        return int.from_bytes(digest[:8], signed=True)
