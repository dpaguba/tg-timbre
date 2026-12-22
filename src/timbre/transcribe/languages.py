from collections.abc import Sequence

LANGUAGES: tuple[tuple[str, str], ...] = (
    ("en", "English"),
    ("de", "Deutsch"),
    ("uk", "Українська"),
    ("ru", "Русский"),
    ("es", "Español"),
    ("fr", "Français"),
    ("it", "Italiano"),
    ("pt", "Português"),
    ("pl", "Polski"),
    ("nl", "Nederlands"),
    ("tr", "Türkçe"),
    ("ar", "العربية"),
    ("zh", "中文"),
    ("ja", "日本語"),
    ("ko", "한국어"),
    ("hi", "हिन्दी"),
    ("cs", "Čeština"),
    ("sv", "Svenska"),
    ("ro", "Română"),
    ("el", "Ελληνικά"),
)

MODELS: tuple[str, ...] = ("tiny", "base", "small", "medium", "large-v3-turbo", "large-v3")
DEFAULT_MODEL = "small"


def pick_model(wanted: str, allowed: Sequence[str]) -> str:
    return wanted if wanted in allowed else allowed[0]
