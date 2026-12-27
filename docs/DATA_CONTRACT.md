# VARIO data contract (initial)

## MAVLink inputs

- HEARTBEAT: used for link freshness.
- GLOBAL_POSITION_INT: lat/lon are degrees * 1e7; relative_alt is millimeters.
- OPTICAL_FLOW: candidate fields are flow_x, flow_y, quality, ground_distance, flow_rate_x/y.
- DISTANCE_SENSOR: candidate range source.

The actual availability, source, semantics and rate of the sensor messages must be verified on the installed Cube firmware and Matek 3901-L0X before VCS uses them.

## Python prototype CSV

`timestamp_s,lat,lon,distance_cm,flow_x,flow_y,flow_quality,ground_surface_rel_cm,surface_rel_cm`

`surface_rel_cm` is `relative_alt_cm - distance_cm`; `ground_surface_rel_cm`
is the surveyed/interpolated bare-soil elevation at the same location, both in
the takeoff reference frame. The processor derives the physical plant height:
`canopy_height_cm = max(0, surface_rel_cm - ground_surface_rel_cm)`.

The generated `prescription_map.csv` begins with this ESP32-readable schema:
`lat,lon,duty_pwm,density_class,canopy_h_cm,vcs,ground_surface_rel_cm`.
Latitude/longitude are MAVLink integer degrees × 1e7, not decimal degrees.

The class is calculated from P90 plant height and LiDAR canopy coverage in a
10-sample window. Distance variance and optical-flow variance are diagnostics,
not spray inputs.

## Safety rule

Any stale/invalid MAVLink/GPS/prescription state forces pump OFF.
Missing or out-of-range ground reference also forces the realtime class to NONE
and therefore keeps the pump OFF.
