reset_tzpath(to=["/my/custom/tzdb"])
a = ZoneInfo("My/Custom/Zone")
reset_tzpath()
b = ZoneInfo("My/Custom/Zone")
del a
del b
c = ZoneInfo("My/Custom/Zone")
