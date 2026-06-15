import re
from dataclasses import dataclass, field
from typing import Optional

from app.core.config import settings


@dataclass
class Entity:
    entity_type: str
    value: str
    start: int
    end: int


@dataclass
class MaskResult:
    text: str
    mapping: dict[str, str] = field(default_factory=dict)


class RegexDetector:

    PATTERNS = {
        "PHONE": re.compile(r"1[3-9]\d{9}"),
        "ID_CARD": re.compile(r"\d{17}[\dXx]"),
        "EMAIL": re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"),
        "BANK_CARD": re.compile(r"\d{16,19}"),
    }

    def detect(self, text: str) -> list[Entity]:
        entities = []
        for etype, pattern in self.PATTERNS.items():
            for match in pattern.finditer(text):
                entities.append(Entity(etype, match.group(), match.start(), match.end()))

        custom = settings.DENSENSITIZE_CUSTOM_PATTERNS
        if custom:
            for i, pat_str in enumerate(custom.split(",")):
                pat_str = pat_str.strip()
                if pat_str:
                    try:
                        pattern = re.compile(pat_str)
                        for match in pattern.finditer(text):
                            entities.append(Entity(f"CUSTOM_{i}", match.group(), match.start(), match.end()))
                    except re.error:
                        pass

        entities.sort(key=lambda e: e.start)
        return entities


class DesensitizeEngine:

    def __init__(self):
        self.regex_detector = RegexDetector()
        self._spacy_nlp = None

    def should_mask(self, llm_provider: str) -> bool:
        if not settings.DESENSITIZE_ENABLED:
            return False
        return llm_provider in settings.desensitize_provider_list

    def _get_spacy_nlp(self):
        if self._spacy_nlp is None:
            try:
                import spacy
                self._spacy_nlp = spacy.load("zh_core_web_sm")
            except (ImportError, OSError):
                self._spacy_nlp = False
        return self._spacy_nlp if self._spacy_nlp is not False else None

    def detect(self, text: str) -> list[Entity]:
        entities = self.regex_detector.detect(text)

        nlp = self._get_spacy_nlp()
        if nlp:
            doc = nlp(text)
            for ent in doc.ents:
                if ent.label_ in ("PERSON", "ORG"):
                    entities.append(Entity("PERSON", ent.text, ent.start_char, ent.end_char))
                elif ent.label_ == "GPE":
                    entities.append(Entity("ADDRESS", ent.text, ent.start_char, ent.end_char))

        entities.sort(key=lambda e: e.start)
        deduped = []
        seen = set()
        for e in entities:
            key = (e.start, e.end)
            if key not in seen:
                seen.add(key)
                deduped.append(e)
        return deduped

    def mask(self, text: str) -> MaskResult:
        entities = self.detect(text)
        if not entities:
            return MaskResult(text=text, mapping={})

        counter: dict[str, int] = {}
        mapping: dict[str, str] = {}
        result = []
        last_end = 0

        for entity in entities:
            if entity.start < last_end:
                continue

            count = counter.get(entity.entity_type, 0)
            token = f"[{entity.entity_type}_{count}]"
            counter[entity.entity_type] = count + 1
            mapping[token] = entity.value

            result.append(text[last_end:entity.start])
            result.append(token)
            last_end = entity.end

        result.append(text[last_end:])
        return MaskResult(text="".join(result), mapping=mapping)

    def restore(self, text: str, mapping: dict[str, str]) -> str:
        for token, value in mapping.items():
            text = text.replace(token, value)
        return text


desensitize_engine = DesensitizeEngine()
