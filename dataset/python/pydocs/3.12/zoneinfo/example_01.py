from zoneinfo import ZoneInfo

a = ZoneInfo(key)
b = ZoneInfo(key)
assert a is b
