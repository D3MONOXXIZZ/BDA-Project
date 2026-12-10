# NYC Taxi Big Data Analytics

Domain vocabulary for analyzing New York City Yellow Taxi trip records, data quality outcomes, and operational demand patterns.

## Language

### Trips & Data Quality

**Valid Trip**:
A Yellow Taxi trip record that falls within the study period and satisfies all physical and financial validity rules (positive fare, realistic distance, duration, and speed).
_Avoid_: Clean row, good record

**Rejected Record**:
A raw trip record excluded during preprocessing because it violates a temporal, financial, or physical validity rule, or is an exact duplicate.
_Avoid_: Bad row, outlier row, corrupt row

**Data Quality Audit**:
A structured accounting of raw records ingested, missing-value rates before imputation, duplicates removed, and records rejected per validity rule.
_Avoid_: Cleaning log, drop summary

### Pricing & Tipping

**Metered Fare**:
The base time-and-distance charge calculated by the taximeter, excluding tips, tolls, taxes, and surcharges.
_Avoid_: Base price, trip cost, fare

**Gross Charge**:
The total amount charged to the passenger, combining metered fare, tips, tolls, taxes, and all surcharges.
_Avoid_: Total fare, revenue, bill

**Credit Card Tip Rate**:
The ratio of tip to metered fare, measured strictly across credit-card trips because cash tips are not recorded by the meter.
_Avoid_: Tip percentage, average tip

### Geography & Time

**Taxi Zone**:
One of the 265 official New York City geographic zones used to classify trip pickup and dropoff locations.
_Avoid_: Neighborhood, area, region

**Borough**:
One of New York City's five administrative boroughs (Manhattan, Brooklyn, Queens, Bronx, Staten Island) plus Newark Airport (EWR), grouping Taxi Zones.
_Avoid_: District, city

**Peak Window**:
Weekday commuter rush periods (Monday–Friday, 07:00–09:59 and 16:00–19:59).
_Avoid_: Rush hour, busy time

**Off-Peak Window**:
All hours outside the Peak Window, including weekday midday, overnight hours, and weekends.
_Avoid_: Quiet hours, non-rush
