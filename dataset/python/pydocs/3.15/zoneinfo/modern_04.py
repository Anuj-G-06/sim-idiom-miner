NYC0 = ZoneInfo("America/New_York")
LA0 = ZoneInfo("America/Los_Angeles")
ZoneInfo.clear_cache(only_keys=["America/New_York"])
NYC1 = ZoneInfo("America/New_York")
LA0 = ZoneInfo("America/Los_Angeles")
NYC0 is NYC1
LA0 is LA1
