import logging
import os
from typing import Any, List, Optional, Tuple


class NERProtector:
    def __init__(self, model_name=None):
        if model_name is None:
            model_name = os.environ.get("SPACY_MODEL", "en_core_web_sm")
        self.enabled = False
        self.nlp: Optional[Any] = None
        log = logging.getLogger(__name__)

        try:
            import spacy

            try:
                self.nlp = spacy.load(model_name)
                self.enabled = True
                log.info("NERProtector: Loaded spaCy model '%s'", model_name)
            except OSError:
                log.warning(
                    "NERProtector: spaCy model '%s' not found. "
                    "Please run 'python -m spacy download %s'",
                    model_name,
                    model_name,
                )
        except ImportError:
            log.warning(
                "NERProtector: spaCy not installed. Install with 'pip install spacy'"
            )
        except Exception as e:
            log.exception("NERProtector: Error loading spaCy: %s", e)

    def find_entities(self, text):
        if not self.enabled:
            return []

        # self.nlp is typed as Optional[Any] to avoid requiring spaCy at import-time
        doc = self.nlp(text)  # type: ignore[operator]
        entities: List[Tuple[int, int, str, str]] = []
        for ent in doc.ents:
            entities.append((ent.start_char, ent.end_char, ent.label_, ent.text))
        return entities


if __name__ == "__main__":
    ner = NERProtector()
    text = "Biden met with Trump in the United States."
    print(f"Text: {text}")
    print(f"Entities: {ner.find_entities(text)}")
