"""Conservative organization matching; short aliases require exact matches."""

import re
from difflib import SequenceMatcher

from esg_lens.nlp.clean import normalized


def matches_organization(entity, alias, threshold, min_chars):
    suffix = r' (?:inc|incorporated|corp|corporation|ltd|limited|plc|llc)$'
    left, right = (re.sub(suffix, '', normalized(value)) for value in (entity, alias))
    if not left or not right:
        return False
    if left == right:
        return True
    if min(len(left), len(right)) < min_chars:
        return False
    return SequenceMatcher(None, left, right, autojunk=False).ratio() >= threshold
