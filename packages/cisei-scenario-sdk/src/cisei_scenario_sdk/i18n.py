from functools import lru_cache
from importlib.resources import files
from types import MappingProxyType
import json


DEFAULT_LANGUAGE = "pt"

SUPPORTED_LANGUAGES = MappingProxyType({
    "pt": "Português",
    "en": "English",
    "es": "Español",
})


def normalize_language(language: str) -> str:
    if not isinstance(language, str):
        raise TypeError("Language must be a string.")

    language = language.strip().lower()

    if language not in SUPPORTED_LANGUAGES:
        raise ValueError(
            f"Unsupported language: {language!r}"
        )

    return language


@lru_cache(maxsize=3)
def _catalog(language: str):
    language = normalize_language(language)

    resource = (
        files("cisei_scenario_sdk")
        .joinpath("resources")
        .joinpath("locales")
        .joinpath(f"{language}.json")
    )

    data = json.loads(
        resource.read_text(encoding="utf-8")
    )

    if not isinstance(data, dict):
        raise ValueError("Invalid translation catalog.")

    if any(
        not isinstance(key, str)
        or not isinstance(value, str)
        for key, value in data.items()
    ):
        raise ValueError("Invalid translation entry.")

    return MappingProxyType(data)


class Translator:

    def __init__(self, language=DEFAULT_LANGUAGE):
        self.set_language(language)

    @property
    def language(self):
        return self._language

    def set_language(self, language):
        language = normalize_language(language)
        _catalog(language)
        self._language = language

    def text(self, key, /, **values):
        catalog = _catalog(self._language)

        if key not in catalog:
            raise KeyError(
                f"Missing translation: {self._language}:{key}"
            )

        template = catalog[key]

        return template.format(**values) if values else template

    __call__ = text
