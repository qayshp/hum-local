"""Shared vote rules for held-out and live Hum motion estimates."""

import math

import numpy as np


DEFAULT_THRESHOLDS = (
    (0.0, 0.0),
    (0.50, 0.10),
    (0.65, 0.15),
    (0.80, 0.20),
    (0.90, 0.25),
)


def vote_margins(votes):
    """Return the difference between the two largest vote shares per row."""
    if votes.shape[1] == 1:
        return votes[:, 0]
    top_two = np.partition(votes, -2, axis=1)[:, -2:]
    return top_two[:, 1] - top_two[:, 0]


def accepts_vote(share, margin, min_share, min_margin):
    # A tied top vote is ambiguous even at the least restrictive setting.
    return margin > 0 and share >= min_share and margin >= min_margin


def check_thresholds(min_share, min_margin):
    if not all(math.isfinite(value) and 0 <= value <= 1 for value in (min_share, min_margin)):
        raise ValueError("Vote share and margin must be between zero and one.")
