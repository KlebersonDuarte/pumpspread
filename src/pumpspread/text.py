import unicodedata


def collapse(text: str) -> str:
    return " ".join(text.split())


def fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", collapse(text))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()
