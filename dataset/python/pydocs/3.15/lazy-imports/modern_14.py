# Before: Inline import (repeated overhead)
def process_data(data):
    import json  # Re-resolved on every call
    return json.dumps(data)

# After: Lazy import at module level
lazy import json

def process_data(data):
    return json.dumps(data)  # Loaded once on first call
