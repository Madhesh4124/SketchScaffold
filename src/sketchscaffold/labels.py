"""Exact label normalization shared by graph scoring and claim identity checks."""

import re
import unicodedata


def node_identity(label: str, kind: str) -> tuple[str, str]:
    words = re.findall(r"\w+", unicodedata.normalize("NFKC", label).casefold())
    if len(words) > 1 and words[-1] == kind:
        words.pop()
    return " ".join(words), kind
