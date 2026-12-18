"""Expand ranked passages without changing their scores or replacing their text."""
from .models import Evidence


def _overlap(left: str, right: str) -> int:
    # Indexing strips boundary whitespace from the 120-character overlap.
    for size in range(min(120, len(left), len(right)), 15, -1):
        if left.endswith(right[:size]):
            return size
    return 0


def expand_windows(hits: list[Evidence], neighbors: dict) -> list[Evidence]:
    for hit in hits:
        i, page = hit.chunk_index, hit.page_number
        if i is None:
            continue
        nearby = neighbors.get(hit.chunk_id, {})
        center = hit.snippet.removeprefix(f"Page {page}\n")
        sides = []
        for direction in (-1, 1):
            p, text = nearby.get(i + direction, (None, ""))
            text = text.removeprefix(f"Page {p}\n").strip()
            if p == page:
                if direction == -1:
                    text = text[:len(text) - _overlap(text, center)]
                else:
                    text = text[_overlap(center, text):]
            elif p is None or page is None or p != page + direction:
                text = ""
            sides.append((p, text.strip()))

        (prev_page, left), (next_page, right) = sides
        # At most three passages go to the local model. Keep every anchor intact.
        room = max(0, 1100 - len(center) - 2)
        before = min(len(left), max(room // 2, room - len(right)))
        left = left[-before:].strip() if before else ""
        right = right[:room - before].strip()
        parts = [(i - 1, prev_page, left), (i, page, center), (i + 1, next_page, right)]
        hit.context_indices = tuple(index for index, _, body in parts if body)
        hit.context_pages = tuple(dict.fromkeys(p for _, p, body in parts if body and p))
        if left or right:
            hit.context_text = "\n".join(body for _, _, body in parts if body)
    return hits
