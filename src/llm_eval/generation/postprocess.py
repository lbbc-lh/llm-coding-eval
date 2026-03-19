from __future__ import annotations

import re


FENCED_BLOCK_RE = re.compile(r"```(?:python)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)


def extract_code(text: str) -> str:
    stripped = text.strip()
    if not stripped:
        return stripped

    fenced = FENCED_BLOCK_RE.search(stripped)
    if fenced:
        return fenced.group(1).strip() + "\n"

    lines = stripped.splitlines()
    filtered = []
    for line in lines:
        if line.strip().startswith("```"):
            continue
        filtered.append(line)
    return "\n".join(filtered).strip() + "\n"
