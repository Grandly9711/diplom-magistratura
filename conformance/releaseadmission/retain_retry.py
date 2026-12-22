"""Validate retry receipts without interpreting them as state changes."""


def versions(receipt):
    """Return the two primary versions from a retry, or reject an inconsistent receipt."""
    observed, current = receipt.get("ObservationVersion"), receipt.get("PhaseVersion")
    if (receipt.get("Action") != "retry" or type(observed) is not int or type(current) is not int
            or not 0 < observed < current < 2**63):
        raise ValueError("invalid versions in Retain retry")
    return observed, current
