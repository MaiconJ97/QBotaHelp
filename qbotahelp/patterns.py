"""Permutations of selected visits, including repeated visits to one line."""


def passage_order(count, pattern="selection", step=1):
    """Return a permutation of zero-based visit positions for the selected pattern."""
    if pattern == "blocks":
        positions = (0, 2, 4, 1, 3)
        return tuple(start + offset for start in range(0, count, 5)
                     for offset in positions if start + offset < count)
    if pattern == "stride":
        if step < 1:
            raise ValueError("Cada N requiere un entero positivo.")
        return tuple(index for start in range(min(step, count)) for index in range(start, count, step))
    return tuple(range(count))
