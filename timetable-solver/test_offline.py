"""
Offline test mode - run solver with a local JSON file instead of API.
Useful for testing without WordPress connection.

Usage:
    python test_offline.py path/to/export.json
"""

import sys
import json
import time
from models import TimetableData, SolutionSet, Solution
from solver import TimetableSolver
from api_client import load_config

def get_solution_signature(solution: Solution) -> str:
    """Create a unique signature for a solution based on its assignments."""
    # Sort assignments to ensure consistent ordering
    assignments = sorted(
        solution.assignments,
        key=lambda a: (a.user_id, a.week_number, a.day_of_week, a.start_time)
    )
    # Create signature from assignment details
    signature_parts = [
        f"{a.user_id}_{a.week_number}_{a.day_of_week}_{a.start_time}_{a.duration_minutes}"
        for a in assignments
    ]
    return "|".join(signature_parts)

def main():
    if len(sys.argv) < 2:
        print("Usage: python test_offline.py <path_to_json_file>")
        print("Example: python test_offline.py e:\\Downloads\\timetable_export_1763470743785.json")
        sys.exit(1)
    
    json_file = sys.argv[1]
    
    # Load config
    try:
        config = load_config('config.yaml')
        print("✓ Config loaded")
    except Exception as e:
        print(f"✗ Failed to load config: {e}")
        sys.exit(1)
    
    # Load JSON file
    try:
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        print(f"✓ Loaded JSON from {json_file}")
    except Exception as e:
        print(f"✗ Failed to load JSON: {e}")
        sys.exit(1)
    
    # Parse timetable data
    try:
        timetable_data = TimetableData.from_dict(data)
        print(f"✓ Parsed timetable data:")
        print(f"  - Students: {len(timetable_data.students)}")
        print(f"  - Weeks: {timetable_data.metadata.n_weeks}")
        print(f"  - Admin slots: {len(timetable_data.admin_availability)}")
    except Exception as e:
        print(f"✗ Failed to parse: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    # Initialize solver
    try:
        solver = TimetableSolver(timetable_data, config)
        print("✓ Solver initialized")
    except Exception as e:
        print(f"✗ Solver init failed: {e}")
        sys.exit(1)
    
    # Generate solutions with min/max runtime and target score
    num_solutions = config['solver']['num_solutions']
    min_time = config['solver']['min_time_seconds']
    max_time = config['solver']['max_time_seconds']
    target_score = config['solver']['target_score']
    time_per_attempt = config['solver']['time_per_attempt']
    max_solutions_to_keep = 20  # Only keep top 20 solutions to prevent memory issues
    
    print(f"\n{'='*60}")
    print(f"GENERATING UP TO {num_solutions} SOLUTIONS")
    print(f"Keeping only top {max_solutions_to_keep} UNIQUE solutions")
    print(f"Minimum runtime: {min_time}s ({min_time/60:.1f} minutes)")
    print(f"Maximum runtime: {max_time}s ({max_time/60:.1f} minutes)")
    print(f"Target score: {target_score}")
    print(f"{'='*60}\n")
    
    solutions = []
    solution_signatures = set()  # Track unique solution signatures
    start_time = time.time()
    attempt = 0
    best_score = 0.0
    total_found = 0  # Track total solutions found (including discarded)
    duplicates_skipped = 0  # Track duplicate solutions
    
    while True:
        elapsed = time.time() - start_time
        
        # Check if we've reached maximum time
        if elapsed >= max_time:
            print(f"\n⏱️  Maximum time limit ({max_time/60:.1f} min) reached")
            print(f"   Best score achieved: {best_score:.4f}")
            break
        
        # Check if we've reached target score AND minimum time
        if best_score >= target_score and elapsed >= min_time:
            print(f"\n🎯 Target score {target_score} reached after {elapsed/60:.1f} minutes!")
            print(f"   Minimum runtime ({min_time/60:.1f} min) satisfied")
            break
        
        # Check if we've found enough solutions (but still need to satisfy min_time)
        if len(solutions) >= num_solutions:
            if elapsed >= min_time:
                print(f"\n✓ Found {num_solutions} solutions and minimum time satisfied")
                break
            else:
                remaining_min_time = min_time - elapsed
                print(f"  Found {num_solutions} solutions, continuing for {remaining_min_time:.0f}s more (minimum runtime)")
        
        attempt += 1
        elapsed_min = elapsed / 60
        
        print(f"\n--- Attempt {attempt} (elapsed: {elapsed_min:.1f} min, solutions: {len(solutions)}, best: {best_score:.4f}) ---")
        
        try:
            solution = solver.solve(solution_number=attempt - 1, max_time_seconds=time_per_attempt)
            
            if solution.score > 0:
                total_found += 1
                
                # Check if this solution is unique
                signature = get_solution_signature(solution)
                if signature in solution_signatures:
                    duplicates_skipped += 1
                    print(f"  ⊘ Duplicate solution (score: {solution.score:.4f}, duplicates: {duplicates_skipped})")
                else:
                    # Add new unique solution
                    solution_signatures.add(signature)
                    solutions.append(solution)
                    
                    # Keep only top N unique solutions by score
                    if len(solutions) > max_solutions_to_keep:
                        solutions.sort(key=lambda s: s.score, reverse=True)
                        # Remove lowest scoring solution and its signature
                        removed = solutions.pop()
                        removed_sig = get_solution_signature(removed)
                        solution_signatures.discard(removed_sig)
                    
                    if solution.score > best_score:
                        best_score = solution.score
                        print(f"  ✓ NEW BEST SCORE: {best_score:.4f} (unique: {len(solutions)}, duplicates: {duplicates_skipped})")
                    else:
                        print(f"  ✓ Valid solution (score: {solution.score:.4f}, unique: {len(solutions)}, duplicates: {duplicates_skipped})")
            else:
                print(f"  ✗ No valid assignment found")
        except Exception as e:
            print(f"  ✗ Error: {e}")
    
    total_time = time.time() - start_time
    
    # Display results
    print(f"\n{'='*60}")
    print(f"RESULTS")
    print(f"{'='*60}")
    print(f"Generated {total_found} valid solutions in {attempt} attempts")
    print(f"Found {total_found - duplicates_skipped} unique solutions ({duplicates_skipped} duplicates)")
    print(f"Kept {len(solutions)} best unique solutions")
    print(f"Total time: {total_time:.1f}s ({total_time/60:.1f} minutes)")
    print(f"Best score: {best_score:.4f}")
    
    if best_score >= target_score:
        print(f"✓ Target score {target_score} achieved!")
    else:
        print(f"⚠️  Target score {target_score} not reached")
    
    print(f"{'='*60}\n")
    
    if solutions:
        best = max(solutions, key=lambda s: s.score)
        print(f"Best solution: {best.name}")
        print(f"  Score: {best.score:.4f}")
        print(f"  Assignments: {len(best.assignments)}")
        
        print(f"\nAssignments:")
        for assignment in best.assignments:
            print(f"  - Student {assignment.user_id}: Week {assignment.week_number}, "
                  f"{assignment.day_of_week} {assignment.start_time} ({assignment.duration_minutes}min)")
        
        # Save solutions to file
        solution_set = SolutionSet(solutions=solutions)
        output_file = "test_solutions.json"
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(solution_set.to_dict(), f, indent=2)
        print(f"\n✓ Solutions saved to {output_file}")
    else:
        print("No valid solutions found!")
    
    print(f"\n{'='*60}\n")

if __name__ == '__main__':
    main()
