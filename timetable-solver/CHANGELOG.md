# Changelog

## 1.0.1

- Fix: Use python3 executable in startup script
- Fix: Change working directory to /app before running solver
- Enhancement: Increase solver_max_time_seconds limit from 3600 to 999999999 for unlimited solving
- Fix: Use Debian snapshot mirrors for reliable Docker builds

## 1.0.0

- Initial release of Timetable Solver addon
- Automatically generates optimized timetables using Google OR-Tools CP-SAT solver
- Integrates with WordPress REST API for data exchange
- Configurable solver parameters and reward weights
- Supports manual start/stop without watchdog
