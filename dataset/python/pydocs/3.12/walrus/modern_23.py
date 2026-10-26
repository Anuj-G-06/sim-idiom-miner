# Top level in if
if match := pattern.match(line):
    return match.group(1)

# Short call
len(lines := f.readlines())
