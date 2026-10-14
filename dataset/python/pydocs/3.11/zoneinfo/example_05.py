zone = ZoneInfo("Pacific/Kwajalein")
str(zone)
dt = datetime(2020, 4, 1, 3, 15, tzinfo=zone)
f"{dt.isoformat()} [{dt.tzinfo}]"
