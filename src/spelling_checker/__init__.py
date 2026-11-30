"""Public spelling correction API."""

from .checker import DictionaryError, SpellingChecker
from .intelligent_checker import IntelligentChecker

__all__ = ["DictionaryError", "IntelligentChecker", "SpellingChecker"]
