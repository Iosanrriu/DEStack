def candidate_a(events):
    return {event["id"]: event for event in events}

def candidate_b(events):
    result = {}
    for event in events:
        # Logical key is intentionally documented: duplicate replays keep first input.
        result.setdefault(event["id"], event)
    return result
