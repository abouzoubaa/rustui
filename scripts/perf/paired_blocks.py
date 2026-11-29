"""Stage P matched 20-second blocks. Rejections are scheduled again only after slot ten."""
import math

BLOCK_SECONDS = 20
PAIR_COUNT = 10
MIN_QUALIFIED = 8


def block_verdict(changes, *, control=False):
    if not MIN_QUALIFIED <= len(changes) <= PAIR_COUNT or not all(map(math.isfinite, changes)):
        return "INCONCLUSIVE"
    if control and all(-3 <= v <= 3 for v in changes):
        return "NEUTRAL"
    if max(changes) <= -3:
        return "GAIN"
    if min(changes) > 3:
        return "REGRESSION"
    if min(changes) >= -3 and max(changes) <= 3:
        return "NEUTRAL"
    return "INCONCLUSIVE"


def paired_blocks(measure, *, control=False):
    """measure returns the deciding metric’s paired change, or None for a rejected pair."""
    accepted = {}
    slots = range(1, PAIR_COUNT + 1)
    for attempt in (1, 2):
        for slot in slots:
            order = "AB" if slot % 2 else "BA"
            change = measure(slot, order, attempt)
            if change is not None:
                if not math.isfinite(change):
                    raise ValueError("invalid paired metric change")
                accepted[slot] = change
        slots = [n for n in slots if n not in accepted]
    changes = [accepted[n] for n in sorted(accepted)]
    return {"qualified_slots": sorted(accepted), "changes_pct": changes,
            "verdict": block_verdict(changes, control=control)}
