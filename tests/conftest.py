"""Block network for the whole suite, including test collection."""

import sys

from guard.sitecustomize import network


def deny_network(event, args):
    if network(event, args):
        raise AssertionError(f"offline test attempted {event}")


sys.addaudithook(deny_network)
