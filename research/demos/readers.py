"""Three executable revisions of a fictional warehouse import routine."""

import csv


def original(path):
    return [line.split(",") for line in path.read_text(encoding="utf-8").splitlines()]


def quote_fix(path):
    return list(csv.reader(path.read_text(encoding="utf-8").splitlines()))


def newline_fix(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.reader(stream))
