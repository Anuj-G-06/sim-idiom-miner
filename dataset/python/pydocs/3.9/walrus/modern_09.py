# Valid
if any(len(longline := line) >= 100 for line in lines):
    print("Extremely long line:", longline)
