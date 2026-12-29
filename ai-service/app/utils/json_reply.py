"""Reading JSON replies from a model."""

import json


def parse_reply(content: str):
    """
    Parse a reply that should be one JSON object. Models sometimes wrap it in a
    list, `[{...}]`; the object inside is what was asked for, so it is returned.
    """
    data = json.loads(content)
    if isinstance(data, list) and len(data) == 1 and isinstance(data[0], dict):
        return data[0]
    return data
