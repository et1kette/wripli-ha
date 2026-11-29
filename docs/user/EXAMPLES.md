# Examples

Ready-to-use automations and dashboard cards for the Wripli custom integration.

The entity IDs below assume a system named "Home" in the Wripli portal, so they start with `home_`. Replace that part
with your own system's name after setting up the integration.

## Automations

### Tell me when the system reports a problem

```yaml
automation:
  - alias: "Water softener problem"
    trigger:
      - trigger: state
        entity_id: binary_sensor.home_problem
        to: "on"
    action:
      - action: notify.notify
        data:
          title: "Water softener"
          message: "Wripli reports {{ states('sensor.home_errors') }} error(s)."
```

### Turn on vacation mode when everyone leaves

```yaml
automation:
  - alias: "Water softener vacation mode"
    trigger:
      - trigger: state
        entity_id: zone.home
        to: "0"
        for:
          hours: 24
    action:
      - action: switch.turn_on
        target:
          entity_id: switch.home_vacation_mode
```

### Warn about a possible leak

Water flowing steadily in the middle of the night usually means a running toilet or a leak.

```yaml
automation:
  - alias: "Water flowing at night"
    trigger:
      - trigger: numeric_state
        entity_id: sensor.home_current_flow
        above: 0.5
        for:
          minutes: 30
    condition:
      - condition: time
        after: "01:00:00"
        before: "05:00:00"
    action:
      - action: notify.notify
        data:
          message: "Water has been flowing for 30 minutes at {{ states('sensor.home_current_flow') }} gal/min."
```

## Dashboard Cards

### System summary

```yaml
type: entities
title: Water Softener
entities:
  - entity: sensor.home_water_used_today
  - entity: sensor.home_current_flow
  - entity: sensor.home_capacity_remaining
  - entity: sensor.home_days_until_regeneration
  - entity: binary_sensor.home_problem
  - entity: switch.home_vacation_mode
  - entity: button.home_regenerate_now
```

### Daily water usage

```yaml
type: statistics-graph
title: Water used per day
entities:
  - sensor.home_water_used_today
stat_types:
  - max
period: day
days_to_show: 14
```

**Water used today** can also be added to the water section of the energy dashboard.

## Related Documentation

- [Configuration Reference](./CONFIGURATION.md) - All configuration options
- [Getting Started](./GETTING_STARTED.md) - Installation and initial setup
- [GitHub Issues](https://github.com/et1kette/wripli-ha/issues) - Report problems
