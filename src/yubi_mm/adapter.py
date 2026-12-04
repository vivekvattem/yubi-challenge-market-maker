"""Local JSONL adapter only. No official venue compatibility is claimed."""
import json
from .model import Event

def read_jsonl(path):
    events = []
    with open(path) as stream:
        for line in stream:
            event = Event(**json.loads(line))
            event.validate()
            events.append(event)
    return events
