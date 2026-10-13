from zoneinfo import ZoneInfo
import datetime as dt
when = dt.datetime(2020, 10, 31, 12, tzinfo=ZoneInfo("America/Los_Angeles"))
print(when)
when.tzname()
when_add = when + dt.timedelta(days=1)
print(when_add)
when_add.tzname()
when = dt.datetime(2020, 11, 1, 1, tzinfo=ZoneInfo("America/Los_Angeles"))
print(when)
print(when.replace(fold=1))

LOS_ANGELES = ZoneInfo("America/Los_Angeles")
when_utc = dt.datetime(2020, 11, 1, 8, tzinfo=dt.timezone.utc)
# Before the PDT -> PST transition
print(when_utc.astimezone(LOS_ANGELES))
# After the PDT -> PST transition
print((when_utc + dt.timedelta(hours=1)).astimezone(LOS_ANGELES))
