# Timetable Solver Add-on Documentation

## Overview

The Timetable Solver add-on automatically generates optimized lesson schedules using Google OR-Tools' constraint satisfaction solver. It fetches timetable data from a WordPress REST API, solves the scheduling problem with multiple solution options, and uploads the results back to WordPress.

## Usage

1. **Install the add-on** from the Home Assistant add-ons store
2. **Configure the add-on** with your WordPress API credentials and solver parameters
3. **Start the add-on** manually to generate new timetable solutions
4. **Stop the add-on** when the solving is complete

The add-on runs once and exits automatically - no continuous monitoring required.

## Configuration

All configuration is done through the add-on's Options tab in Home Assistant.

### API Configuration

- **base_url** (string, required): WordPress domain (e.g., `www.example.com`)
- **use_https** (boolean): Use HTTPS for API calls (default: true)
- **username** (string, required): WordPress API username
- **password** (string, required): WordPress API password

### Reward Weights (1-10 scale)

Higher values = more importance in optimization

- **preferred_slot** (integer): Bonus when student gets a preferred time slot (default: 7)
- **compactness** (integer): Penalty reduction for minimizing gaps in daily schedule (default: 10)
- **early_start** (integer): Bonus for starting the day early (default: 5)
- **availability_match** (integer): Bonus for availability overlap between student and admin (default: 8)
- **weekly_consistency** (integer): Bonus for consistent scheduling across weeks (default: 9)

### Solver Settings

- **min_time_seconds** (integer, 1-3600): Minimum solving time in seconds (default: 60)
- **max_time_seconds** (integer, 1-3600): Maximum solving time in seconds (default: 600)
- **target_score** (float, 0-1): Stop solving if this quality score is reached (default: 0.88)
- **num_solutions** (integer, 1-100): Target number of solutions to generate (default: 20)
- **time_per_attempt** (integer, 1-600): Seconds allocated per solution attempt (default: 60)
- **random_seed** (integer, 0-9999999): Seed for reproducibility (default: 42)
- **num_workers** (integer, 0-32): CPU workers (0 = auto-detect, default: 0)

### Optimization Settings

- **gap_penalty_multiplier** (float): Penalty multiplier for schedule gaps (default: 1.0)
- **early_start_bonus_multiplier** (float): Multiplier for early start bonus (default: 1.0)
- **preferred_slot_bonus_multiplier** (float): Multiplier for preferred slot bonus (default: 1.0)

## How It Works

1. **Fetch**: Retrieves timetable constraints and requirements from WordPress API
2. **Solve**: Generates multiple optimized solutions using constraint satisfaction solver
3. **Rank**: Scores and sorts solutions by quality
4. **Upload**: Sends all solutions back to WordPress for review and selection

## Troubleshooting

### Add-on fails to start

- Check your WordPress credentials are correct
- Verify the WordPress domain is reachable
- Check Home Assistant logs for detailed error messages

### Solving takes too long

- Increase `max_time_seconds` if you want more comprehensive solutions
- Reduce `num_solutions` to generate fewer solutions
- Increase `target_score` to stop early when quality is good enough

### No solutions found

- Verify that constraints aren't over-specified
- Check that availability data is correctly configured in WordPress
- Ensure there's enough flexibility in the schedule

## Support

For issues and feature requests, visit the GitHub repository where this add-on is hosted.
