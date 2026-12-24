"""The host injects the canonical key function at the ingestion boundary."""


def index(entries, key):
    result = {}
    for name, revision, value in entries:
        result[key(name)] = (revision, value)
    return result
