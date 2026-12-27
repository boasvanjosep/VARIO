# VARIO Software Testing Log

This log records the history of testing performed on the VARIO software project. It differentiates clearly between purely software/simulated logic (**SIMULATION VERIFIED**) and real-world embedded functionality (**HARDWARE NOT YET VERIFIED**).

---

## Historical Tests (Manual)

### Test A - Sensor Simulator Execution
Command:
```powershell
python simulate_sensor.py --output ../data/simulated/sensor_samples.csv
```
Result:
```text
Wrote 1000 samples
```
Status: PASS (SIMULATION VERIFIED)

### Test B - VCS Processing Execution
Command:
```powershell
python vario_process.py --input ../data/simulated/sensor_samples.csv --output ../data/prescription/prescription_map.csv
```
Result:
```text
Wrote 100 prescription points to ..\data\prescription\prescription_map.csv

DENSE 37
MEDIUM 26
NONE 25
SPARSE 12
```
Status: PASS (SIMULATION VERIFIED)

### Test C - Prescription Schema Verification
Result:
```text
DENSE    255
MEDIUM   170
NONE     0
SPARSE   90
```
Status: PASS (SIMULATION VERIFIED)

### Test D - GPS Lookup Implementation
Result: 100 points loaded, but only `NONE` was initially demonstrated due to identical GPS coordinates across all classes.
Status: PARTIAL (SIMULATION VERIFIED) -> FIXED (See Automated Tests)

---

## Automated Tests (Added During Code Audit)

During the codebase audit, several issues were identified and fixed:
- **Simulation Canopy Model**: The original simulator generated `canopy_height_cm` independently of `distance_cm`. It was updated to model a physical assumption of a drone flying at 200cm altitude (`canopy_height_cm = 200.0 - distance_cm`). *Note: This remains a synthetic assumption and is NOT experimentally validated.*
- **GPS Distance Validation**: Confirmed that the `haversine_m` implementation correctly treats lat/lon inputs and provides outputs in meters.
- **NaN Handling in VCS**: The logic for VCS classification was made robust to `NaN` and `None` inputs, defaulting safely to `NONE`.
- **Geographically Distinct Classes**: The simulator now outputs distinct coordinates for each class (`NONE`, `SPARSE`, `MEDIUM`, `DENSE`), allowing for complete testing of GPS lookup.

### Automated Test Output
All regression tests were written in `pytest`.
Command:
```powershell
python -m pytest -q
```
Result:
```text
...........................                                              [100%]
27 passed in 0.36s
```
Status: PASS (SIMULATION VERIFIED)

### Verified Test Cases
| Component | Test Case | Status | Evidence |
| --------- | --------- | ------ | -------- |
| VCS Calculation | Math validation & NaN robustness | PASS (SIMULATION VERIFIED) | pytest |
| VCS Boundary Check | Exact boundaries [0.0, 0.25, 0.50, 0.75, 1.0] | PASS (SIMULATION VERIFIED) | pytest |
| PWM Mapping | NONE (0), SPARSE (90), MEDIUM (170), DENSE (255) | PASS (SIMULATION VERIFIED) | pytest |
| GPS Distance | Haversine distance unit conversion | PASS (SIMULATION VERIFIED) | pytest |
| GPS Lookup | Query NONE | PASS (SIMULATION VERIFIED) | pytest |
| GPS Lookup | Query SPARSE | PASS (SIMULATION VERIFIED) | pytest |
| GPS Lookup | Query MEDIUM | PASS (SIMULATION VERIFIED) | pytest |
| GPS Lookup | Query DENSE | PASS (SIMULATION VERIFIED) | pytest |
| End-to-End Pipeline | 100 points with semantics enforced | PASS (SIMULATION VERIFIED) | pytest |

---

## Hardware/Embedded Testing Status

**IMPORTANT:** The simulated test suite only validates software logic. It does NOT validate real hardware components. The following are outstanding tests that require physical deployment:

| Component | Test Case | Status |
| --------- | --------- | ------ |
| ESP32 Build | Compile ESP32 firmware | NOT YET VERIFIED |
| ESP32 Demo | Verify DEMO_MODE PWM output | NOT YET VERIFIED |
| SD Card Storage | Hardware read/write functionality | NOT YET VERIFIED |
| MAVLink Telemetry | Read real Cube Orange+ Heartbeat & GPS | NOT YET VERIFIED |
| Matek 3901-L0X | Read real LiDAR & Optical Flow metrics | NOT YET VERIFIED |
| Pump Actuation | Validate real pump PWM control via MOSFET | NOT YET VERIFIED |
| Real Field VCS | Validate classification accuracy on real plants | NOT YET VERIFIED |
