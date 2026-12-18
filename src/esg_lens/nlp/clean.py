"""Text normalization and conservative duplicate detection, without eager models."""
import re
from difflib import SequenceMatcher


def normalized(text):
    return ' '.join(re.findall(r'\w+', text.casefold()))


def clean_text(text):
    text = re.sub(r'(?:Read more at|Follow us on|Copyright \d{4}|All rights reserved).*',
                  '', text, flags=re.IGNORECASE)
    return ' '.join(text.split())


def near_duplicate(text, previous, threshold, min_tokens):
    text = normalized(text)
    if not text:
        return False
    return any(text == other or (
        min(len(text.split()), len(other.split())) >= min_tokens
        and SequenceMatcher(None, text, other, autojunk=False).ratio() >= threshold
    ) for other in previous)


class TextCleaner:
    """Compatibility facade using the same process-wide spaCy registry as inference."""
    @property
    def nlp(self):
        from esg_lens.nlp.registry import model_registry
        return model_registry.language

    def clean_boilerplate(self, text):
        return clean_text(text)

    def split_into_sentences(self, text):
        return [sentence.text.strip() for sentence in self.nlp(text).sents if sentence.text.strip()]

    def normalize(self, text):
        return ' '.join(text.split())


text_cleaner = TextCleaner()
