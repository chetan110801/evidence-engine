"""Step 6, check: the rules that no text can talk its way around. Plain code.

1. No checked quote, no sentence.
2. The label is computed from the checked quotes. The model doesn't choose it.

A quote can be right word for word and still turn the meaning: "power posing raises testosterone",
cut out of "We found no evidence that power posing raises testosterone". So the visitor always gets
the whole sentence, cut out of the abstract by this code, and a quote that leaves out such a denial
doesn't count.

The check proves that a sentence stands in the paper. It can't prove that it is the paper's own
result: that needs a reader, so the evals measure it.
"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Protocol

from evidence_engine.records import (
    Checked,
    Dropped,
    Judgement,
    Kind,
    Label,
    ReadPaper,
    Sentence,
    Stance,
)

FEWEST_WORDS = 5  # to a program, an empty quote is part of every text
MOST_WORDS = 80  # of a sentence. A longer one is mostly a text without full stops
_QUOTE_MARKS = str.maketrans(dict.fromkeys("‘’‚‛′`", "'") | dict.fromkeys("“”„‟″«»", '"'))
_LINK = re.compile(r"://|\bwww\.|\]\(", re.IGNORECASE)
# The end of a sentence, but not the full stop in "S. Typhi", "Li et al. (2010)" or "4% vs. 2%".
_END = re.compile(r"""(?<!\b[A-Z])(?<!\bal)(?<!\bvs)([.!?]["')\]]*)\s+(?=["'(\[]*[A-Z0-9])""")
_NEXT_CLAUSE = re.compile(r"[,;:]\s|\b(?:but|although|while|whereas)\b", re.IGNORECASE)
_TURNS_IT = re.compile(
    r"\b(?:no|not(?! only)|never|neither|nor|none|cannot|without|fail\w*|unable|lack\w*|unlikely"
    r"|whether|hypothesi[sz]ed)\b|n't\b",
    re.IGNORECASE,
)


class Row(Protocol):
    """A row of the form, for a claim or for a question."""

    @property
    def n(self) -> int: ...
    @property
    def stance(self) -> Stance: ...
    @property
    def quote(self) -> str: ...


def check(
    kind: Kind,
    papers: Sequence[ReadPaper],
    rows: Sequence[Row],
    sentences: Sequence[tuple[str, Sequence[int]]],
) -> Checked:
    dropped: list[Dropped] = []
    counted: dict[int, Judgement] = {}
    stances: dict[int, set[Stance]] = {}
    for row in rows:
        stances.setdefault(row.n, set()).add(row.stance)

    for row in rows:
        why, places = None, []
        if not 1 <= row.n <= len(papers):
            why = "there is no such paper"
        elif len(stances[row.n]) > 1:
            why = "one paper, two different stances"
        elif row.stance == "doesnt_say":
            continue  # needs no quote, and isn't counted
        elif row.n in counted:
            why = "the same paper once more"
        elif len(re.findall(r"\w+(?:[-'’]\w+)*", row.quote)) < FEWEST_WORDS:
            why = "the quote is too short"
        elif not (places := list(find(row.quote, papers[row.n - 1].abstract))):
            why = "the quote isn't in this paper's abstract"
        elif all(place.turned for place in places):
            why = "the words in front of the quote turn its meaning"
        if why:
            dropped.append(Dropped(what="row", paper=row.n, text=row.quote, why=why))
        else:
            sentence = next(place.sentence for place in places if not place.turned)
            counted[row.n] = Judgement(
                paper=row.n, stance=row.stance, quote=sentence, quote_found=True
            )

    kept: list[Sentence] = []
    for text, numbers in sentences:
        checked = tuple(sorted({n for n in numbers if n in counted}))
        if not text.strip() or not checked:
            dropped.append(Dropped(what="sentence", text=text, why="no checked quote behind it"))
        elif _LINK.search(text):
            dropped.append(Dropped(what="sentence", text=text, why="it contains a link"))
        else:
            kept.append(Sentence(text=text.strip(), papers=checked))

    judgements = tuple(counted[n] for n in sorted(counted))
    label = _label(kind, [j.stance for j in judgements], has_answer=bool(kept))
    return Checked(
        label=label, judgements=judgements, sentences=tuple(kept), dropped=tuple(dropped)
    )


@dataclass(frozen=True)
class Place:
    """Where a quote stands in an abstract."""

    sentence: str  # the whole one, as the abstract writes it
    turned: bool  # the words in front of it deny it or leave it open


def find(quote: str, abstract: str) -> Iterator[Place]:
    """Word for word. Only capitals, spaces and the shape of quotation marks don't count.

    A quote may not begin or end inside a word: "able to repeat it" stands in "unable to repeat
    it", and "significant effect" in "non-significant effect".
    """
    text = " ".join(abstract.split())
    same = text.translate(_QUOTE_MARKS)  # one sign for one sign, so the places stay the same
    wanted = re.escape(" ".join(quote.translate(_QUOTE_MARKS).split()))
    ends = list(_END.finditer(same))
    for match in re.finditer(rf"(?<![\w‐‑–-]){wanted}(?![\w‐‑–-])", same, re.IGNORECASE):
        start = max([0, *(end.end() for end in ends if end.end() <= match.start())])
        stop = min([len(text), *(end.end(1) for end in ends if end.end(1) >= match.end())])
        sentence = text[start:stop]
        if len(sentence.split()) > MOST_WORDS:
            sentence = f"… {text[match.start() : match.end()]} …"
        # Only the same clause counts: "Mood didn't change, but [memory improved]" is a good quote.
        clause = _NEXT_CLAUSE.split(same[start : match.start()])[-1]
        yield Place(sentence, turned=_TURNS_IT.search(clause) is not None)


def _label(kind: Kind, stances: Sequence[Stance], *, has_answer: bool) -> Label | None:
    if kind == "question":  # a question gets no label, unless there is nothing to say
        return None if has_answer else "Not enough evidence"
    match ("supports" in stances, "contradicts" in stances):
        case (True, True):
            return "Papers disagree"
        case (True, False):
            return "Supported"
        case (False, True):
            return "Contradicted"
        case _:
            return "Not enough evidence"
