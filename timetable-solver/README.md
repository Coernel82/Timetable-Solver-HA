# Google OR-Tools Timetable Solver

A constraint satisfaction solver for creating optimal weekly lesson schedules using Google OR-Tools CP-SAT. This solver integrates with the CB Timetable WordPress plugin to automatically generate high-quality timetable solutions based on student and admin availability.

## Features

- **Constraint Satisfaction**: Guarantees all hard constraints (availability, lesson duration, frequency)
- **Configurable Rewards**: Optimize for student preferences, schedule compactness, and early start times
- **Multiple Solutions**: Generate 20 diverse solutions ranked by quality score
- **WordPress Integration**: Fetch/upload data via REST API with Basic Auth
- **Flexible Configuration**: YAML-based configuration for easy customization

## Installation

### Prerequisites

- Python 3.8 or higher
- pip package manager

### Setup

1. **Clone or download this repository**

2. **Install dependencies**:
   ```powershell
   pip install -r requirements.txt
   ```

3. **Configure the solver**:
   Edit `config.yaml` with your settings:
   ```yaml
   api:
     base_url: "student-manager.local"
     username: "your_wordpress_username"
     password: "your_wordpress_password"
   
   rewards:
     preferred_slot: 10    # 1-10 scale
     compactness: 7
     early_start: 5
   
   solver:
     max_time_seconds: 1200  # 20 minutes
     num_solutions: 20
   ```

## Configuration

### API Settings

- **base_url**: WordPress site domain (without http:// or trailing slash)
- **use_https**: Set to `true` for HTTPS connections (default: `false`)
- **username**: WordPress admin username for Basic Authentication
- **password**: WordPress admin password for Basic Authentication

### Reward Weights (1-10 scale)

- **preferred_slot**: Bonus when students get their "preferred" time slots
- **compactness**: Reward for minimizing gaps in the daily schedule (quadratic penalty)
- **early_start**: Bonus for starting lessons early in the day (per-day first lesson)
- **availability_match**: Bonus for students with high availability overlap with admin
  - Students with availability >= admin's total time get maximum score (10)
  - Scaled linearly: 50% overlap = score 5, 100% overlap = score 10
  - Encourages scheduling students who have more flexible availability

Higher weights = more importance in the optimization objective.

### Solver Parameters

- **max_time_seconds**: Total time budget for all solutions (default: 1200 = 20 minutes)
- **num_solutions**: Number of different solutions to generate (default: 20)
- **random_seed**: Base seed for reproducibility (varied per solution for diversity)

## Usage

Run the solver from the command line:

```powershell
python main.py
```

### Offline Testing Mode

To test the solver with a downloaded JSON file (without WordPress API):

```powershell
python test_offline.py path\to\export.json
```

Example:
```powershell
python test_offline.py e:\Downloads\timetable_export_1763470743785.json
```

This generates 5 test solutions and saves them to `test_solutions.json`.

### Workflow

1. **Fetch Data**: Downloads timetable data from WordPress REST API endpoint:
   ```
   GET http://student-manager.local/wp-json/cb-timetable/v1/export
   ```

2. **Solve**: Generates 20 diverse solutions using CP-SAT with configurable rewards

3. **Rank**: Sorts solutions by quality score (0.0 to 1.0)

4. **Upload**: Posts all solutions back to WordPress:
   ```
   POST http://student-manager.local/wp-json/cb-timetable/v1/import
   ```

### Expected Output

```
============================================================
GOOGLE OR-TOOLS TIMETABLE SOLVER
============================================================

✓ Configuration loaded from config.yaml
✓ API client initialized

------------------------------------------------------------
Fetching timetable data from http://student-manager.local/wp-json/cb-timetable/v1/export...
Successfully fetched data for 15 students
✓ Timetable data fetched successfully
  - Students: 15
  - Weeks in pattern: 2
  - Admin availability slots: 240
------------------------------------------------------------

Solver initialized:
  - 48 time slots per day
  - 240 admin availability slots
  - 15 students to schedule
  - Reward weights: preferred=10, compactness=7, early_start=5

============================================================
GENERATING 20 SOLUTIONS
Total time budget: 1200s (20.0 minutes)
Time per solution: 60.0s
============================================================

=== Solving (attempt 1) ===
  Student 123: 156 possible lesson placements
  ...
  Starting CP-SAT solver (max 60s, seed 42)...
  Solve completed in 12.34s: OPTIMAL
  Found solution with 30 assignments, score: 0.8542
  ✓ Solution 1/20 complete (score: 0.8542)

...

============================================================
Solution generation complete:
  - Generated: 20/20 valid solutions
  - Time taken: 987.2s (16.5 minutes)
============================================================

============================================================
SOLUTION RANKING
============================================================
 1. Solution 5           | Score: 0.9123 | Assignments: 30
 2. Solution 12          | Score: 0.8956 | Assignments: 30
 3. Solution 1           | Score: 0.8542 | Assignments: 30
 ...
============================================================

------------------------------------------------------------
Uploading 20 solutions to http://student-manager.local/wp-json/cb-timetable/v1/import...
Successfully uploaded solutions
✓ Solutions uploaded successfully!
------------------------------------------------------------

============================================================
✓ TIMETABLE SOLVING COMPLETE
============================================================
  Best solution score: 0.9123
  Total solutions uploaded: 20
  Best solution has 30 lesson assignments
============================================================
```

## How It Works

### Progressive Student Exclusion

When the solver cannot find a valid schedule for all students (due to insufficient admin availability or conflicts), it automatically:

1. Attempts to solve with all students first
2. If infeasible, progressively excludes lowest-priority students
3. Returns the best partial solution with `unscheduled_students` list
4. Unscheduled students are marked with a reason (e.g., "Excluded due to insufficient capacity")

This ensures you always get the best possible solution, even when constraints are tight.

### Hard Constraints (MUST be satisfied)

1. **Admin Availability**: Lessons only when admin is available
2. **Student Availability**: Lessons only when student is available
3. **Lesson Duration**: Each lesson exactly matches student's required duration
4. **Lesson Frequency**: Each student gets exactly `lessons_per_n_weeks` lessons
5. **No Overlaps**: Admin cannot teach multiple students simultaneously

### Soft Constraints (Optimized)

1. **Preferred Slots**: Bonus for scheduling in student's "preferred" times
2. **Compactness**: Quadratic penalty for gaps in daily schedule (minimizes fragmentation)
3. **Early Start**: Bonus for starting the first lesson of each day early

### Optimization Formula

```
Score = Σ(preferred_slot_bonus × student_priority)
      + Σ(early_start_bonus × position_factor)
      + Σ(compactness_bonus - gap²_penalty)
```

### Solution Diversity

Each solution uses a different random seed to explore the solution space:
- Solution 1: seed = base_seed + 0
- Solution 2: seed = base_seed + 1
- ...
- Solution 20: seed = base_seed + 19

This generates genuinely different timetable arrangements while maintaining constraint satisfaction.

## File Structure

```
cb-or-timetable-resolver/
├── config.yaml          # Configuration file (API, rewards, solver params)
├── main.py             # Main entry point
├── solver.py           # CP-SAT solver implementation
├── models.py           # Data models for JSON parsing
├── api_client.py       # WordPress REST API client
├── requirements.txt    # Python dependencies
└── README.md          # This file
```

## JSON Structure Notes

The WordPress plugin exports JSON with this structure:
```json
{
  "settings": {
    "start_time": "09:00",
    "end_time": "21:00",
    "interval_minutes": 15,
    "n_weeks": 2,
    "min_lesson_duration": 45,
    "max_lesson_duration": 90,
    "schedule_start_date": ""
  },
  "students": [
    {
      "user_id": 56,
      "priority_score": 5,
      "lesson_preferences": {
        "lessons_per_n_weeks": "1",
        "lesson_duration_minutes": "45"
      },
      "availability": [...]
    }
  ],
  "admin_availability": [...],
  "export_timestamp": "2025-11-18 13:59:02"
}
```

**Key differences from specification:**
- `settings` is at root level (not in `metadata`)
- `lesson_preferences` is a nested object in students
- Numeric values are strings in JSON (`"1"` not `1`)
- Week numbers in availability are strings (`"1"` not `1`)

The solver automatically handles these conversions.

## Troubleshooting

### No Valid Solutions Found

**Symptoms**: "No valid solutions found!" error

**Possible causes**:
- Insufficient admin availability for all requested lessons
- Student availability doesn't overlap with admin availability
- Over-constrained problem (too many students, not enough time slots)

**Solutions**:
- Increase admin availability in WordPress
- Reduce `lessons_per_n_weeks` for some students
- Check that student availability overlaps with admin availability

### Low Quality Scores

**Symptoms**: All solutions have scores below 0.5

**Possible causes**:
- Few students getting "preferred" time slots
- Fragmented schedule with many gaps
- Late-starting lessons

**Solutions**:
- Adjust reward weights in `config.yaml`
- Increase admin availability during preferred times
- Review student preference settings in WordPress

### API Connection Errors

**Symptoms**: "Failed to fetch timetable data" or "Failed to upload solutions"

**Possible causes**:
- Incorrect `base_url` in config.yaml
- Invalid username/password
- WordPress site not accessible
- REST API endpoint disabled

**Solutions**:
- Verify `base_url` (no http:// prefix, no trailing slash)
- Check username/password are correct
- Test endpoint manually: `http://student-manager.local/wp-json/cb-timetable/v1/export`
- Ensure CB Timetable plugin is active and REST API enabled

### Timeout Before Finding Solutions

**Symptoms**: Only a few solutions found before time limit

**Possible causes**:
- Very large problem (many students, many time slots)
- Highly constrained availability

**Solutions**:
- Increase `max_time_seconds` in config.yaml
- Reduce `num_solutions` to focus on quality over quantity
- Simplify the problem (fewer students or shorter time range)

## Advanced Configuration

### Adjusting Optimization Multipliers

In `config.yaml`, you can fine-tune the optimization:

```yaml
optimization:
  gap_penalty_multiplier: 1.0        # Increase to penalize gaps more heavily
  early_start_bonus_multiplier: 1.0  # Increase to prioritize early starts
  preferred_slot_bonus_multiplier: 1.0  # Increase to prioritize preferences
```

### Changing Time Limits

To balance solution quality vs. quantity:

```yaml
solver:
  max_time_seconds: 600   # Shorter time (10 min) for faster results
  num_solutions: 10       # Fewer solutions, higher quality each
```

Or:

```yaml
solver:
  max_time_seconds: 3600  # Longer time (60 min) for exhaustive search
  num_solutions: 50       # More solution diversity
```

## License

This project is provided as-is for use with the CB Timetable WordPress plugin.

## Support

For issues or questions, please refer to the CB Timetable plugin documentation or contact your system administrator.
