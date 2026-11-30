"""Protect named entities with a locally installed spaCy model."""

import os
from typing import Optional


class NERProtector:
    def __init__(self, model_name: Optional[str] = None):
        model_name = model_name or os.environ.get("SPACY_MODEL", "en_core_web_sm")
        self.nlp = None
        try:
            import spacy

            self.nlp = spacy.load(model_name)
            self.status = f"enabled ({model_name})"
        except ImportError:
            self.status = "unavailable (spaCy is not installed)"
        except Exception as error:
            self.status = f"unavailable ({model_name}: {error})"

    @property
    def enabled(self) -> bool:
        return self.nlp is not None

    def find_entities(self, text: str) -> list[tuple[int, int, str, str]]:
        if self.nlp is None:
            return []
        try:
            return [
                (ent.start_char, ent.end_char, ent.label_, ent.text)
                for ent in self.nlp(text).ents
            ]
        except Exception as error:
            self.nlp = None
            self.status = f"unavailable (spaCy inference failed: {error})"
            return []
