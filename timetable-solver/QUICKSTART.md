# Quick Start Guide

## First Time Setup (5 minutes)

### 1. Install Python Dependencies

```powershell
pip install -r requirements.txt
```

### 2. Configure Your Credentials

```powershell
# Copy the example config
Copy-Item config.yaml.example config.yaml

# Edit config.yaml with your WordPress credentials
notepad config.yaml
```

Update these values in `config.yaml`:
- `api.base_url`: Your WordPress site domain (e.g., "student-manager.local")
- `api.username`: Your WordPress admin username
- `api.password`: Your WordPress admin password

### 3. Run the Solver

```powershell
python main.py
```

## What Happens Next?

1. **Fetches data** from WordPress (students, availability, settings)
2. **Generates 20 solutions** over ~20 minutes using Google OR-Tools
3. **Ranks solutions** by quality score (best first)
4. **Uploads all solutions** back to WordPress for admin review

## Expected Runtime

- **Total time**: ~20 minutes (configurable in `config.yaml`)
- **Solutions**: 20 different timetables (configurable)
- **Output**: Console progress updates + uploaded results

## Customization

### Quick Adjustments in config.yaml

**More emphasis on student preferences:**
```yaml
rewards:
  preferred_slot: 10  # Maximum weight
  compactness: 5      # Reduce others
  early_start: 3
```

**Faster testing (fewer solutions):**
```yaml
solver:
  max_time_seconds: 300  # 5 minutes
  num_solutions: 5       # Just 5 solutions
```

**More exploration time:**
```yaml
solver:
  max_time_seconds: 3600  # 60 minutes
  num_solutions: 50       # 50 different solutions
```

## Troubleshooting

**Error: "No valid solutions found"**
- Check admin has enough availability in WordPress
- Verify students have overlapping availability with admin
- Reduce total requested lesson hours

**Error: "Failed to fetch timetable data"**
- Check `base_url` in config.yaml (no http://, no trailing slash)
- Verify username/password are correct
- Test URL manually: `http://your-site.local/wp-json/cb-timetable/v1/export`

**Error: "Import yaml could not be resolved"**
- Run: `pip install -r requirements.txt`

## Next Steps

1. Review uploaded solutions in WordPress admin panel
2. Select best solution for implementation
3. Adjust reward weights if needed and re-run
4. Compare multiple runs for optimal results

See `README.md` for full documentation.
