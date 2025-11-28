"""
Main entry point for the Google OR-Tools timetable solver.
Orchestrates the entire workflow: fetch data, solve, upload solutions.
"""

# Version: 1.0.0

import sys
import time
from typing import List
import logging

from api_client import TimetableAPIClient, load_config
from solver import TimetableSolver
from models import Solution, SolutionSet


# Set up logging configuration at module level
logging.basicConfig(
    level=logging.CRITICAL,  # Only CRITICAL logs will be shown
    format='%(asctime)s %(levelname)s %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)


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


def generate_solutions(solver: TimetableSolver, config: dict) -> List[Solution]:
    """
    Generate multiple diverse solutions using the solver.
    Runs for minimum 10 minutes, maximum 30 minutes.
    Stops if target score (0.8) is reached after minimum time.
    
    Args:
        solver: Initialized TimetableSolver instance
        config: Configuration dictionary
        
    Returns:
        List of Solution objects
    """
    num_solutions = config['solver']['num_solutions']
    min_time = config['solver']['min_time_seconds']
    max_time = config['solver']['max_time_seconds']
    target_score = config['solver']['target_score']
    time_per_attempt = config['solver']['time_per_attempt']
    max_solutions_to_keep = 20  # Only keep top 20 solutions to prevent memory issues
    
    logging.info(f"\n{'='*60}")
    logging.info(f"GENERATING UP TO {num_solutions} SOLUTIONS")
    logging.info(f"Keeping only top {max_solutions_to_keep} UNIQUE solutions")
    logging.info(f"Minimum runtime: {min_time}s ({min_time/60:.1f} minutes)")
    logging.info(f"Maximum runtime: {max_time}s ({max_time/60:.1f} minutes)")
    logging.info(f"Target score: {target_score}")
    logging.info(f"{'='*60}")
    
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
            logging.critical(f"Maximum time limit ({max_time/60:.1f} min) reached. Best score: {best_score:.4f}")
            break
        
        # Check if we've reached target score AND minimum time
        if best_score >= target_score and elapsed >= min_time:
            logging.critical(f"Target score {target_score} reached after {elapsed/60:.1f} minutes! Minimum runtime satisfied.")
            break
        
        # Check if we've found enough solutions (but still need to satisfy min_time)
        if len(solutions) >= num_solutions:
            if elapsed >= min_time:
                logging.critical(f"Found {num_solutions} solutions and minimum time satisfied.")
                break
            else:
                remaining_min_time = min_time - elapsed
                logging.info(f"Found {num_solutions} solutions, continuing for {remaining_min_time:.0f}s more (minimum runtime)")
        
        attempt += 1
        elapsed_min = elapsed / 60
        
        logging.info(f"\n--- Attempt {attempt} (elapsed: {elapsed_min:.1f} min, solutions: {len(solutions)}, best: {best_score:.4f}) ---")
        
        try:
            solution = solver.solve(
                solution_number=attempt - 1,
                max_time_seconds=time_per_attempt
            )
            
            if solution.score > 0:  # Only keep valid solutions
                total_found += 1
                
                # Check if this solution is unique
                signature = get_solution_signature(solution)
                if signature in solution_signatures:
                    duplicates_skipped += 1
                    logging.debug(f"Duplicate solution (score: {solution.score:.4f}, duplicates: {duplicates_skipped})")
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
                        logging.info(f"NEW BEST SCORE: {best_score:.4f} (unique: {len(solutions)}, duplicates: {duplicates_skipped})")
                    else:
                        logging.debug(f"Valid solution (score: {solution.score:.4f}, unique: {len(solutions)}, duplicates: {duplicates_skipped})")
            else:
                logging.warning("No valid assignment found")
        
        except Exception as e:
            logging.critical(f"Error: {e}")
    
    total_elapsed = time.time() - start_time
    logging.critical(f"Solution generation complete: Found: {total_found} valid solutions, Unique: {total_found - duplicates_skipped} ({duplicates_skipped} duplicates), Kept: {len(solutions)} best unique solutions, Total attempts: {attempt}, Best score: {best_score:.4f}, Time taken: {total_elapsed:.1f}s ({total_elapsed/60:.1f} minutes)")
    
    if best_score >= target_score:
        logging.critical(f"Target score {target_score} achieved!")
    else:
        logging.critical(f"Target score {target_score} not reached (best: {best_score:.4f})")
    
    logging.info(f"{'='*60}\n")
    
    return solutions


def rank_and_display_solutions(solutions: List[Solution]) -> List[Solution]:
    """
    Sort solutions by score and display summary.
    
    Args:
        solutions: List of Solution objects
        
    Returns:
        Sorted list (best first)
    """
    # Sort by score descending
    ranked = sorted(solutions, key=lambda s: s.score, reverse=True)
    
    logging.info("\n" + "="*60)
    logging.info("SOLUTION RANKING")
    logging.info("="*60)
    
    for i, solution in enumerate(ranked):
        num_assignments = len(solution.assignments)
        unscheduled_info = ""
        if solution.unscheduled_students:
            unscheduled_info = f" | Unscheduled: {len(solution.unscheduled_students)}"
        logging.info(f"{i+1:2d}. {solution.name:20s} | Score: {solution.score:.4f} | Assignments: {num_assignments}{unscheduled_info}")
    
    logging.info("="*60 + "\n")
    
    return ranked


def main():
    """Main execution function."""
    logging.critical("\n" + "="*60)
    logging.critical("GOOGLE OR-TOOLS TIMETABLE SOLVER")
    logging.critical("="*60 + "\n")
    
    # Load configuration
    try:
        config = load_config('config.yaml')
        logging.critical("Configuration loaded from config.yaml")
    except Exception as e:
        logging.critical(f"Failed to load config: {e}")
        sys.exit(1)
    
    # Initialize API client
    try:
        api_client = TimetableAPIClient(
            base_url=config['api']['base_url'],
            username=config['api']['username'],
            password=config['api']['password'],
            use_https=config['api'].get('use_https', False)
        )
        logging.critical("API client initialized")
    except Exception as e:
        logging.critical(f"Failed to initialize API client: {e}")
        sys.exit(1)
    
    # Fetch timetable data
    try:
        logging.info("\n" + "-"*60)
        timetable_data = api_client.fetch_timetable_data()
        logging.critical("Timetable data fetched successfully")
        logging.info(f"Students: {len(timetable_data.students)}")
        logging.info(f"Weeks in pattern: {timetable_data.metadata.n_weeks}")
        logging.info(f"Admin availability slots: {len(timetable_data.admin_availability)}")
        logging.info("-"*60)
    except Exception as e:
        logging.critical(f"Failed to fetch timetable data: {e}")
        sys.exit(1)
    
    # Initialize solver
    try:
        solver = TimetableSolver(timetable_data, config)
        logging.critical("Solver initialized")
    except Exception as e:
        logging.critical(f"Failed to initialize solver: {e}")
        sys.exit(1)
    
    # Generate solutions
    try:
        solutions = generate_solutions(solver, config)
        
        if not solutions:
            logging.critical("No valid solutions found! This could mean: Insufficient admin availability, Conflicting student requirements, Over-constrained problem")
            sys.exit(1)
        
        logging.critical(f"Generated {len(solutions)} valid solutions")
    except Exception as e:
        logging.critical(f"Failed during solution generation: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    # Rank solutions
    ranked_solutions = rank_and_display_solutions(solutions)
    
    # Prepare solution set for upload
    solution_set = SolutionSet(solutions=ranked_solutions)
    
    # Upload solutions
    try:
        logging.info("-"*60)
        result = api_client.upload_solutions(solution_set)
        logging.critical("Solutions uploaded successfully!")
        logging.info(f"Server response: {result}")
        logging.info("-"*60)
    except Exception as e:
        logging.critical(f"Failed to upload solutions: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    logging.critical("\n" + "="*60)
    logging.critical("✓ TIMETABLE SOLVING COMPLETE")
    logging.critical("="*60)
    logging.critical(f"Best solution score: {ranked_solutions[0].score:.4f}")
    logging.critical(f"Total solutions uploaded: {len(ranked_solutions)}")
    logging.critical(f"Best solution has {len(ranked_solutions[0].assignments)} lesson assignments")
    logging.critical("="*60 + "\n")


if __name__ == '__main__':
    main()
