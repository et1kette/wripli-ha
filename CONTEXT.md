# Wripli

How a Wripli water softener's usage reaches Home Assistant through the wripli.com portal, and the portal's quirks that
shape what Home Assistant can trust.

## Language

**Hourly usage table**:
The portal's per-day list of gallons used in each of the day's 24 hours, midnight first, stamped with the day it
belongs to. The source of water used today.
_Avoid_: hourly chart, usage graph

**Dashboard tile**:
The "Gallons Used Today" figure on the portal's dashboard page. Known to show another day's total for a while after
8am, so it is never the source of water used today.
_Avoid_: used-today tile, today counter

**Usage day**:
The calendar day, in Home Assistant's time zone, whose hourly usage table counts as today; it changes a grace period
after midnight so the previous day's last hour is still collected.
_Avoid_: portal day, today

**Publication lag**:
How long after an hour ends its usage appears in the hourly usage table. Usually 15–20 minutes, but several hours can
arrive together, up to four hours late, even while the device reports live.
_Avoid_: delay, update interval

**Capacity remaining**:
Gallons the softener can still treat before it must regenerate. Falls by exactly the water the house uses, so it is
the device's own meter.
_Avoid_: capacity, reserve

**Regeneration**:
The softener's cleaning cycle, which refills capacity remaining to full. Its own water goes to the drain and does not
count as water used.
_Avoid_: regen, recharge, reset
