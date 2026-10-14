from zoneinfo import ZoneInfo

NYC0 = ZoneInfo("America/New_York")
NYC0 is ZoneInfo("America/New_York")
ZoneInfo.clear_cache()
NYC1 = ZoneInfo("America/New_York")
NYC0 is NYC1
NYC1 is ZoneInfo("America/New_York")
