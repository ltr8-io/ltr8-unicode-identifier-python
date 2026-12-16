"""
Where, in a text that a form changed, the character written starts whose form holds the value's
character at an index: the last code point boundary whose prefix is in a form that is a prefix of
the value that stops at or before the index. A form puts a text in order in segments that are in
order apart, so such a boundary ends a segment. Between two is a run that the form composes or
reorders as one, which is answered by its start, and a character that the form deletes is passed
over.

The boundaries are bisected by the length of the form of each prefix, so that a text of n code
points is put in the form O(log n) times and not n. Two properties of the forms make the bisection
exact, and the tests hold both of them over every form:

- a boundary whose prefix's form is the value's ends a segment, so the form of every longer prefix
  begins with it; and
- the form of a prefix is never more than ``SHRINK`` code points longer than the form of a longer
  prefix that is the value's.

The length is not monotone: ``L`` and U+0304 are two characters in NFC, and with U+0323 after them
one, U+1E38, U+0323 being reordered before U+0304 and each composing. So a bisection that stops at a
boundary whose prefix's form is too long has proved only the boundaries ``SHRINK`` further on not to
be the answer.
"""

from typing import Final

from ._forms import apply
from ._types import Normalization

# The most that the form of a prefix shrinks once more of the text is read, in code points: one on
# every Unicode version the host's forms are measured on, by a composition that waits on a mark
# reordered before another. Four leaves room for a chain of them.
SHRINK: Final = 4


def written_index(text: str, form: Normalization, value: str, value_index: int) -> int:
    """
    The index in ``text``, in code points, of the character written whose form, in the form of
    ``text``, which is ``value``, is the value's at ``value_index``. ``text`` holds no lone
    surrogate.
    """
    size = len(text)
    # The form of each boundary's prefix that has been asked for: its length, and how much of it is
    # the value's, from its start. Only O(log n) are, so that they are held by boundary and not for
    # every one. The first boundary's is empty.
    length = {0: 0}
    agree = {0: 0}

    def measured(k: int) -> int:
        if k not in length:
            prefix = apply(form, text[:k])
            if value.startswith(prefix):
                same = len(prefix)
            else:
                same = 0
                for ours, theirs in zip(prefix, value, strict=False):
                    if ours != theirs:
                        break
                    same += 1
            length[k] = len(prefix)
            agree[k] = same
        return length[k]

    # Each round bisects the boundaries below ``below`` for the last whose prefix's form is short
    # enough to be the answer, and judges it. Where its form is not the value's, the answer's form
    # is a prefix of its own, which bounds the answer's length by how much of it agrees. Every round
    # lowers ``below``, and the first boundary, whose form is empty, is always one.
    below = size + 1
    most = value_index
    # A boundary that is the value's, with a form no longer than ``most``: the answer is no earlier.
    known = 0
    while True:
        lo = known
        hi = below
        while hi - lo > 1:
            mid = (lo + hi) >> 1
            if measured(mid) > most + SHRINK:
                hi = mid
            else:
                lo = mid
                if length[mid] <= most and agree[mid] == length[mid]:
                    known = mid
        measured(lo)
        if agree[lo] == length[lo]:
            if length[lo] <= most:
                return lo
        else:
            most = min(most, agree[lo])
            if length[known] > most:
                known = 0
        below = lo
