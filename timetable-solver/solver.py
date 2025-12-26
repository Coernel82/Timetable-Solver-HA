"""
Google OR-Tools CP-SAT based timetable solver.
Implements constraint satisfaction with configurable reward-based optimization.
"""

from ortools.sat.python import cp_model
from typing import List, Dict, Tuple, Set, Any, Optional
from datetime import datetime, timedelta
import logging
import time

from models import TimetableData, Student, Assignment, Solution, UnscheduledStudent

# Set up logging configuration at module level
logging.basicConfig(
    level=logging.CRITICAL,  # Only CRITICAL logs will be shown
    format='%(asctime)s %(levelname)s %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)


class TimetableSolver:
    """Constraint Programming solver for lesson scheduling."""

    def __init__(self, data: TimetableData, config: Dict[str, Any]):
        """
        Initialize the solver with timetable data and configuration.

        Args:
            data: TimetableData containing students, admin availability, settings
            config: Configuration dictionary with reward weights and solver params
        """
        self.data = data
        self.config = config
        self.settings = data.settings
        
        # Extract reward weights (1-10 scale)
        self.reward_preferred_slot = config['rewards']['preferred_slot']
        self.reward_compactness = config['rewards']['compactness']
        self.reward_early_start = config['rewards']['early_start']
        self.reward_availability_match = config['rewards'].get('availability_match', 5)
        self.reward_weekly_consistency = config['rewards'].get('weekly_consistency', 9)

        # Extract new reward weights
        distribution_strategy = config['rewards'].get('distribution_strategy', 5)  # 0-10 slider
        self.reward_minimize_days = 10 - distribution_strategy  # Inverse relationship
        self.reward_evenly_spread = distribution_strategy      # Direct relationship
        self.reward_min_lessons_per_day = config['rewards'].get('min_lessons_per_day', 5)
        self.reward_min_lessons_threshold = config['rewards'].get('min_lessons_threshold', 3)
        
        # Build time slot mapping
        self.time_slots = self._build_time_slots()
        self.slot_to_index = {slot: idx for idx, slot in enumerate(self.time_slots)}
        
        # Build availability sets for efficient lookup
        self.admin_availability_set = self._build_admin_availability_set()
        self.student_availability_map = self._build_student_availability_map()
        
        # Calculate admin total availability in minutes
        self.admin_total_minutes = len(self.admin_availability_set) * self.settings.interval_minutes
        
        # Pre-calculate availability overlap scores for each student
        self.student_availability_scores = self._calculate_availability_scores()
        
        logging.info(f"Solver initialized:")
        logging.info(f"  - {len(self.time_slots)} time slots per day")
        logging.info(f"  - {len(self.admin_availability_set)} admin availability slots ({self.admin_total_minutes} minutes)")
        logging.info(f"            - {len(data.students)} students to schedule")
        logging.info(f"  - Reward weights: preferred={self.reward_preferred_slot}, "
              f"compactness={self.reward_compactness}, early_start={self.reward_early_start}, "
              f"availability={self.reward_availability_match}, weekly_consistency={self.reward_weekly_consistency}, "
              f"minimize_days={self.reward_minimize_days}, evenly_spread={self.reward_evenly_spread}, "
              f"min_lessons_per_day={self.reward_min_lessons_per_day}")

    def _build_time_slots(self) -> List[str]:
        """Build list of all possible time slots in a day."""
        start = datetime.strptime(self.settings.start_time, "%H:%M")
        end = datetime.strptime(self.settings.end_time, "%H:%M")
        interval = timedelta(minutes=self.settings.interval_minutes)
        
        slots = []
        current = start
        while current < end:
            slots.append(current.strftime("%H:%M:%S"))
            current += interval
        
        return slots

    def _build_admin_availability_set(self) -> Set[Tuple[int, str, str]]:
        """Build set of (week, day, time_slot) tuples for admin availability."""
        return {
            (slot.week_number, slot.day_of_week, slot.time_slot)
            for slot in self.data.admin_availability
        }

    def _build_student_availability_map(self) -> Dict[int, Dict[str, Set[Tuple[int, str, str]]]]:
        """
        Build nested map of student availability with preference tracking.
        
        Returns:
            {user_id: {'preferred': set(...), 'available': set(...)}}
        """
        availability_map = {}
        
        for student in self.data.students:
            user_map = {'preferred': set(), 'available': set()}
            
            for slot in student.availability:
                key = (slot.week_number, slot.day_of_week, slot.time_slot)
                user_map[slot.preference_type].add(key)
            
            availability_map[student.user_id] = user_map
        
        return availability_map

    def _calculate_availability_scores(self) -> Dict[int, float]:
        """
        Calculate availability overlap score for each student.
        
        Score ranges from 0 to 10 based on how much student availability overlaps
        with admin availability relative to admin's total availability.
        
        Returns:
            Dict mapping user_id to availability score (0-10)
        """
        scores = {}
        
        for student in self.data.students:
            # Get all student availability slots (preferred + available)
            student_slots = (
                self.student_availability_map[student.user_id]['preferred'] |
                self.student_availability_map[student.user_id]['available']
            )
            
            # Count how many overlap with admin availability
            overlapping_slots = student_slots & self.admin_availability_set
            student_available_minutes = len(overlapping_slots) * self.settings.interval_minutes
            
            # Calculate score: 0-10 based on overlap percentage
            if self.admin_total_minutes > 0:
                overlap_ratio = student_available_minutes / self.admin_total_minutes
                # Cap at 1.0 (100%), then scale to 0-10
                score = min(1.0, overlap_ratio) * 10.0
            else:
                score = 0.0
            
            scores[student.user_id] = score
        
        return scores

    def _get_lesson_slots(self, week: int, day: str, start_slot_idx: int, duration_minutes: int) -> List[Tuple[int, str, str]]:
        """
        Get all time slots needed for a lesson of given duration.
        
        Args:
            week: Week number
            day: Day of week
            start_slot_idx: Index of starting time slot
            duration_minutes: Lesson duration in minutes
            
        Returns:
            List of (week, day, time_slot) tuples
        """
        num_slots = duration_minutes // self.settings.interval_minutes
        slots = []
        
        for i in range(num_slots):
            slot_idx = start_slot_idx + i
            if slot_idx >= len(self.time_slots):
                return []  # Lesson extends past end of day
            slots.append((week, day, self.time_slots[slot_idx]))
        
        return slots

    def _is_valid_lesson_start(self, student: Student, week: int, day: str, start_slot_idx: int) -> bool:
        """
        Check if a lesson can start at this position for this student.
        
        Validates:
        - All required slots exist in admin availability
        - All required slots exist in student availability
        - Lesson doesn't extend past end of day
        """
        lesson_slots = self._get_lesson_slots(week, day, start_slot_idx, student.lesson_duration_minutes)
        
        if not lesson_slots:
            return False
        
        # Check admin availability
        if not all(slot in self.admin_availability_set for slot in lesson_slots):
            return False
        
        # Check student availability (either preferred or available)
        student_avail = self.student_availability_map[student.user_id]
        all_student_slots = student_avail['preferred'] | student_avail['available']
        
        if not all(slot in all_student_slots for slot in lesson_slots):
            return False
        return True

    def _count_preferred_slots(self, student: Student, week: int, day: str, start_slot_idx: int) -> int:
        """Count how many slots of this lesson are in student's preferred times."""
        lesson_slots = self._get_lesson_slots(week, day, start_slot_idx, student.lesson_duration_minutes)
        student_preferred = self.student_availability_map[student.user_id]['preferred']
        
        return sum(1 for slot in lesson_slots if slot in student_preferred)

    def solve(self, solution_number: int = 0, max_time_seconds: int = 60) -> Solution:
        """
        Solve the timetabling problem with CP-SAT.
        If no solution found with all students, progressively exclude lowest-priority students.
        
        Args:
            solution_number: Index for solution naming and random seed variation
            max_time_seconds: Time limit for this solve attempt
            
        Returns:
            Solution object with assignments and quality score
        """
        logging.info(f"\n=== Solving (attempt {solution_number + 1}) ===")
        
        # Try solving with all students first
        students_to_schedule = list(self.data.students)
        excluded_students = []
        while students_to_schedule:
            solution = self._solve_with_students(
                students_to_schedule,
                solution_number,
                max_time_seconds
            )
            if solution is not None:
                # Add excluded students to unscheduled list
                for student in excluded_students:
                    solution.unscheduled_students.append(UnscheduledStudent(
                        user_id=student.user_id,
                        reason=f"Excluded due to insufficient capacity (priority score: {student.priority_score})"
                    ))
                return solution
            # If no solution, find the student with the least possible valid lesson starts and exclude them
            min_valid = None
            min_valid_count = None
            for student in students_to_schedule:
                valid_count = 0
                for week in range(1, self.data.metadata.n_weeks + 1):
                    for day in self.settings.days_of_week:
                        for slot_idx in range(len(self.time_slots)):
                            if self._is_valid_lesson_start(student, week, day, slot_idx):
                                valid_count += 1
                if min_valid_count is None or valid_count < min_valid_count:
                    min_valid = student
                    min_valid_count = valid_count
            if min_valid is not None:
                excluded_students.append(min_valid)
                students_to_schedule = [s for s in students_to_schedule if s.user_id != min_valid.user_id]
            else:
                # If all students have valid starts but still unsolvable, exclude lowest priority
                min_priority_student = min(students_to_schedule, key=lambda s: s.priority_score)
                excluded_students.append(min_priority_student)
                students_to_schedule = [s for s in students_to_schedule if s.user_id != min_priority_student.user_id]
        # Still no solution - return empty solution with all students unscheduled
        logging.warning(f"  Could not find any valid solution")
        all_unscheduled = [
            UnscheduledStudent(
                user_id=student.user_id,
                reason="Unable to schedule due to insufficient admin availability or conflicts"
            )
            for student in self.data.students
        ]
        return Solution(
            name=f"Solution {solution_number + 1} (NO VALID SCHEDULE)",
            score=0.0,
            assignments=[],
            unscheduled_students=all_unscheduled
        )

    def _reduce_low_priority_lessons(self, students: List[Student]) -> Tuple[List[Student], List[Tuple[int, int, int]]]:
        """
        Create a modified student list with reduced lesson frequencies for low-priority students.
        
        Only reduces lessons for students with:
        - priority_score < 5
        - lessons_per_n_weeks > 1
        
        Args:
            students: Original student list
            
        Returns:
            Tuple of (modified_students_list, reduction_info)
            reduction_info: List of (user_id, original_lessons, reduced_lessons)
        """
        from copy import deepcopy
        
        modified_students = []
        reduction_info = []
        
        for student in students:
            # Check if student qualifies for lesson reduction
            if student.priority_score < 5 and student.lessons_per_n_weeks > 1:
                # Create a modified copy with reduced lessons
                modified_student = deepcopy(student)
                original_lessons = student.lessons_per_n_weeks
                
                # Reduce by 1 lesson (minimum 1)
                modified_student.lessons_per_n_weeks = max(1, student.lessons_per_n_weeks - 1)
                
                modified_students.append(modified_student)
                reduction_info.append((student.user_id, original_lessons, modified_student.lessons_per_n_weeks))
                
                logging.debug(f"Reducing student {student.user_id}: {original_lessons} → {modified_student.lessons_per_n_weeks} lessons (priority: {student.priority_score})")
            else:
                # Keep original student
                modified_students.append(student)
        
        return modified_students, reduction_info

    def _solve_with_students(
        self,
        students: List[Student],
        solution_number: int,
        max_time_seconds: int
    ) -> Optional[Solution]:
        """
        Internal solver method for a specific set of students.
        
        Returns:
            Solution if feasible, None if infeasible
        """
        start_time = time.time()
        
        model = cp_model.CpModel()
        
        # === DECISION VARIABLES ===
        # lesson_vars[student_id][week][day][start_slot_idx] = BoolVar
        lesson_vars = {}
        
        for student in students:
            student_vars = {}
            
            for week in range(1, self.data.metadata.n_weeks + 1):
                for day in self.settings.days_of_week:
                    for slot_idx in range(len(self.time_slots)):
                        if self._is_valid_lesson_start(student, week, day, slot_idx):
                            var = model.NewBoolVar(
                                f'lesson_s{student.user_id}_w{week}_{day}_t{slot_idx}'
                            )
                            student_vars[(week, day, slot_idx)] = var
            
            lesson_vars[student.user_id] = student_vars
            logging.debug(f"Student {student.user_id}: {len(student_vars)} possible lesson placements")
        
        # === HARD CONSTRAINTS ===
        
        # 1. Each student gets exactly lessons_per_n_weeks lessons
        for student in students:
            student_vars = lesson_vars[student.user_id]
            model.Add(sum(student_vars.values()) == student.lessons_per_n_weeks)
        
        # 2. No overlapping lessons in admin's schedule
        # For each (week, day, time_slot), at most one lesson can occupy it
        slot_occupation = {}  # (week, day, slot_idx) -> list of variables
        
        for student in students:
            duration_slots = student.lesson_duration_minutes // self.settings.interval_minutes
            
            for (week, day, start_idx), var in lesson_vars[student.user_id].items():
                # This lesson occupies slots [start_idx, start_idx + duration_slots)
                for offset in range(duration_slots):
                    occupied_slot = (week, day, start_idx + offset)
                    if occupied_slot not in slot_occupation:
                        slot_occupation[occupied_slot] = []
                    slot_occupation[occupied_slot].append(var)
        
        for slot, vars_list in slot_occupation.items():
            if len(vars_list) > 1:
                model.Add(sum(vars_list) <= 1)
        
        # === SOFT CONSTRAINTS (OPTIMIZATION OBJECTIVE) ===
        
        objective_terms = []
        
        # 1. Preferred slot bonus
        preferred_bonus_vars = []
        for student in students:
            for (week, day, start_idx), var in lesson_vars[student.user_id].items():
                num_preferred = self._count_preferred_slots(student, week, day, start_idx)
                if num_preferred > 0:
                    bonus = num_preferred * self.reward_preferred_slot * student.priority_score
                    preferred_bonus_vars.append(var * bonus)
        
        if preferred_bonus_vars:
            objective_terms.append(sum(preferred_bonus_vars))
        
        # 2. Availability match bonus
        # Reward students with high availability overlap with admin
        availability_bonus_vars = []
        for student in students:
            availability_score = self.student_availability_scores.get(student.user_id, 0)
            # Apply bonus for each lesson assigned to this student
            for (week, day, start_idx), var in lesson_vars[student.user_id].items():
                # Bonus = availability_score * reward_weight * priority
                bonus = int(availability_score * self.reward_availability_match * student.priority_score)
                if bonus > 0:
                    availability_bonus_vars.append(var * bonus)
        
        if availability_bonus_vars:
            objective_terms.append(sum(availability_bonus_vars))
        
        # 3. Early start bonus (per day)
        # Reward based on first lesson of each day starting early
        early_start_vars = []
        
        for week in range(1, self.data.metadata.n_weeks + 1):
            for day in self.settings.days_of_week:
                # For each time slot, track if it's the first lesson of the day
                for slot_idx in range(len(self.time_slots)):
                    # Collect all lessons starting at this slot on this day
                    lessons_at_slot = []
                    for student in students:
                        key = (week, day, slot_idx)
                        if key in lesson_vars[student.user_id]:
                            lessons_at_slot.append(lesson_vars[student.user_id][key])
                    
                    if lessons_at_slot:
                        # Bonus inversely proportional to slot index (earlier = better)
                        # Max bonus at slot 0, zero bonus at last slot
                        max_slots = len(self.time_slots)
                        early_bonus = ((max_slots - slot_idx) / max_slots) * self.reward_early_start * 100
                        
                        for lesson_var in lessons_at_slot:
                            early_start_vars.append(lesson_var * int(early_bonus))
        
        if early_start_vars:
            objective_terms.append(sum(early_start_vars))
        
        # 4. Compactness bonus (minimize gaps by penalizing empty slots between lessons)
        # For each slot, check if it's empty with lessons both before and after
        compactness_vars = []

        if self.reward_compactness > 0:
            for week in range(1, self.data.metadata.n_weeks + 1):
                for day in self.settings.days_of_week:
                    # For each slot, track if any lesson occupies it
                    slot_occupied_vars = {}
                    for slot_idx in range(len(self.time_slots)):
                        slot_key = (week, day, slot_idx)
                        if slot_key in slot_occupation and slot_occupation[slot_key]:
                            # Create boolean: true if this slot is occupied
                            is_occupied = model.NewBoolVar(f'slot_occ_w{week}_{day}_s{slot_idx}')
                            model.AddBoolOr(slot_occupation[slot_key]).OnlyEnforceIf(is_occupied)
                            model.AddBoolAnd([v.Not() for v in slot_occupation[slot_key]]).OnlyEnforceIf(is_occupied.Not())
                            slot_occupied_vars[slot_idx] = is_occupied

                    if len(slot_occupied_vars) < 2:
                        continue  # Need at least 2 slots to have gaps

                    # For each slot, determine if it's a gap
                    # A slot is a gap if: it's empty AND has occupied slots before AND after
                    for slot_idx in sorted(slot_occupied_vars.keys()):
                        slot_key = (week, day, slot_idx)

                        # Collect all occupied slot booleans before this slot
                        slots_before = [slot_occupied_vars[idx] for idx in slot_occupied_vars.keys() if idx < slot_idx]
                        # Collect all occupied slot booleans after this slot
                        slots_after = [slot_occupied_vars[idx] for idx in slot_occupied_vars.keys() if idx > slot_idx]

                        if not slots_before or not slots_after:
                            continue  # Can't be a gap if no slots before/after

                        # Create boolean: true if at least one slot before is occupied
                        has_lesson_before = model.NewBoolVar(f'has_before_w{week}_{day}_s{slot_idx}')
                        model.AddBoolOr(slots_before).OnlyEnforceIf(has_lesson_before)
                        model.AddBoolAnd([s.Not() for s in slots_before]).OnlyEnforceIf(has_lesson_before.Not())

                        # Create boolean: true if at least one slot after is occupied
                        has_lesson_after = model.NewBoolVar(f'has_after_w{week}_{day}_s{slot_idx}')
                        model.AddBoolOr(slots_after).OnlyEnforceIf(has_lesson_after)
                        model.AddBoolAnd([s.Not() for s in slots_after]).OnlyEnforceIf(has_lesson_after.Not())

                        # Create boolean: true if current slot is empty
                        is_empty = model.NewBoolVar(f'is_empty_w{week}_{day}_s{slot_idx}')
                        if slot_idx in slot_occupied_vars:
                            model.Add(is_empty == slot_occupied_vars[slot_idx].Not())
                        else:
                            model.Add(is_empty == 1)  # Slot can't be occupied, always empty

                        # Gap exists if: has_lesson_before AND has_lesson_after AND is_empty
                        is_gap = model.NewBoolVar(f'gap_w{week}_{day}_s{slot_idx}')
                        model.AddBoolAnd([has_lesson_before, has_lesson_after, is_empty]).OnlyEnforceIf(is_gap)
                        model.AddBoolOr([has_lesson_before.Not(), has_lesson_after.Not(), is_empty.Not()]).OnlyEnforceIf(is_gap.Not())

                        # Penalize each gap slot
                        gap_penalty_per_slot = self.reward_compactness * 10  # -100 per gap slot with compactness=10
                        compactness_vars.append(is_gap * (-gap_penalty_per_slot))

        if compactness_vars:
            objective_terms.append(sum(compactness_vars))
        
        # 5. Weekly consistency bonus
        # Reward when lessons are at the same day/time across different weeks
        # This promotes predictable, regular schedules (e.g., every Wednesday at 16:00)
        weekly_consistency_vars = []
        
        if self.data.metadata.n_weeks > 1:
            for student in students:
                if student.lessons_per_n_weeks < 2:
                    continue  # Need at least 2 lessons to have consistency
                
                # For each possible (day, start_slot) combination
                for day in self.settings.days_of_week:
                    for slot_idx in range(len(self.time_slots)):
                        # Collect variables for this day/time across all weeks
                        same_time_vars = []
                        for week in range(1, self.data.metadata.n_weeks + 1):
                            key = (week, day, slot_idx)
                            if key in lesson_vars[student.user_id]:
                                same_time_vars.append(lesson_vars[student.user_id][key])
                        
                        # If we have slots at this time in multiple weeks, reward consistency
                        if len(same_time_vars) >= 2:
                            # Bonus when multiple lessons are at the same time
                            # Use quadratic bonus: if 2 lessons at same time, bonus = 2^2 = 4
                            # if 3 lessons at same time, bonus = 3^2 = 9, etc.
                            consistency_bonus = int(self.reward_weekly_consistency * 100 * student.priority_score)
                            
                            # For each pair of lessons at the same time, add bonus
                            for i in range(len(same_time_vars)):
                                for j in range(i + 1, len(same_time_vars)):
                                    # Bonus when both lessons are scheduled (AND condition)
                                    # Using auxiliary variable to represent AND
                                    and_var = model.NewBoolVar(f'consistency_s{student.user_id}_{day}_t{slot_idx}_w{i}_w{j}')
                                    model.AddBoolAnd([same_time_vars[i], same_time_vars[j]]).OnlyEnforceIf(and_var)
                                    model.AddBoolOr([same_time_vars[i].Not(), same_time_vars[j].Not()]).OnlyEnforceIf(and_var.Not())
                                    weekly_consistency_vars.append(and_var * consistency_bonus)
        
        if weekly_consistency_vars:
            objective_terms.append(sum(weekly_consistency_vars))

        # 6. Minimize days used reward
        # Penalizes using many days; rewards compact schedules
        if self.reward_minimize_days > 0:
            minimize_days_vars = []

            # Count days with at least one lesson
            unique_days = {}  # (week, day) -> list of lesson vars on that day

            for student in students:
                for (week, day, start_idx), var in lesson_vars[student.user_id].items():
                    day_key = (week, day)
                    if day_key not in unique_days:
                        unique_days[day_key] = []
                    unique_days[day_key].append(var)

            # For each day that has lessons, apply a penalty term
            # Lower weight = stronger preference to use fewer days
            for day_key, lesson_vars_on_day in unique_days.items():
                # Create OR variable: true if any lesson on this day is scheduled
                day_active_var = model.NewBoolVar(f'day_active_w{day_key[0]}_{day_key[1]}')
                model.AddBoolOr(lesson_vars_on_day).OnlyEnforceIf(day_active_var)
                model.AddBoolAnd([v.Not() for v in lesson_vars_on_day]).OnlyEnforceIf(day_active_var.Not())

                # Apply penalty: each day used incurs a cost
                # The cost is inversely related to reward_minimize_days
                day_penalty = self.reward_minimize_days * 10
                minimize_days_vars.append(day_active_var * day_penalty)

            if minimize_days_vars:
                objective_terms.append(sum(minimize_days_vars))

        # 7. Evenly spread lessons over available days
        # Rewards when lessons are distributed evenly across days
        if self.reward_evenly_spread > 0:
            evenly_spread_vars = []

            # Count total lessons and available days
            total_lessons = sum(s.lessons_per_n_weeks * self.data.metadata.n_weeks for s in students)
            available_days = len(self.settings.days_of_week) * self.data.metadata.n_weeks

            if available_days > 0 and total_lessons > 0:
                # Target: lessons distributed evenly would have ~total_lessons/available_days per day
                target_per_day = total_lessons / available_days

                # For each possible day, count lessons and reward if close to target
                lessons_per_day = {}  # (week, day) -> list of lesson vars

                for student in students:
                    for (week, day, start_idx), var in lesson_vars[student.user_id].items():
                        day_key = (week, day)
                        if day_key not in lessons_per_day:
                            lessons_per_day[day_key] = []
                        lessons_per_day[day_key].append(var)

                # Calculate reward based on variance from target distribution
                # Days with lesson counts close to target get higher reward
                for day_key, day_lesson_vars in lessons_per_day.items():
                    # Count how many lessons on this day (each lesson var that's true)
                    # Apply continuous reward: higher reward when count is close to target
                    # Use a quadratic penalty: (count - target)^2
                    # Since we can't use quadratic easily in CP-SAT, use linear approximation

                    # Reward for reaching around the target
                    target_bonus = max(1, int(target_per_day)) * self.reward_evenly_spread * 10

                    for lesson_var in day_lesson_vars:
                        evenly_spread_vars.append(lesson_var * target_bonus)

            if evenly_spread_vars:
                objective_terms.append(sum(evenly_spread_vars))

        # 8. Minimum lessons per day reward
        # Rewards days that have at least n lessons scheduled
        if self.reward_min_lessons_per_day > 0:
            min_lessons_vars = []

            # For each possible (week, day), count lessons and apply reward if >= threshold
            lessons_per_day = {}  # (week, day) -> list of lesson vars

            for student in students:
                for (week, day, start_idx), var in lesson_vars[student.user_id].items():
                    day_key = (week, day)
                    if day_key not in lessons_per_day:
                        lessons_per_day[day_key] = []
                    lessons_per_day[day_key].append(var)

            # For each day, create a variable that's true if day has >= threshold lessons
            for day_key, day_lesson_vars in lessons_per_day.items():
                if len(day_lesson_vars) >= self.reward_min_lessons_threshold:
                    # Create auxiliary variable: true if at least threshold lessons on this day
                    threshold_met_var = model.NewBoolVar(f'threshold_met_w{day_key[0]}_{day_key[1]}')

                    # Count how many lessons are scheduled on this day
                    lesson_count_sum = sum(day_lesson_vars)

                    # threshold_met_var is true when lesson_count_sum >= threshold
                    # Use constraint: if threshold_met_var is true, sum >= threshold
                    model.Add(lesson_count_sum >= self.reward_min_lessons_threshold).OnlyEnforceIf(threshold_met_var)
                    model.Add(lesson_count_sum < self.reward_min_lessons_threshold).OnlyEnforceIf(threshold_met_var.Not())

                    # Apply reward: once per day when threshold is met
                    reward_amount = self.reward_min_lessons_per_day * 10
                    min_lessons_vars.append(threshold_met_var * reward_amount)

            if min_lessons_vars:
                objective_terms.append(sum(min_lessons_vars))

        # Combine all objective terms
        if objective_terms:
            model.Maximize(sum(objective_terms))
        
        # === SOLVE ===
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = max_time_seconds
        solver.parameters.random_seed = self.config['solver']['random_seed'] + solution_number
        solver.parameters.enumerate_all_solutions = False
        
        # Enable multi-threading with all CPU cores
        num_workers = self.config['solver'].get('num_workers', 0)
        if num_workers == 0:
            # Auto-detect: use all available CPU cores
            import os
            num_workers = os.cpu_count() or 4
        solver.parameters.num_search_workers = num_workers
        
        # Enable parallel search strategies for maximum CPU utilization
        solver.parameters.search_branching = cp_model.PORTFOLIO_SEARCH
        solver.parameters.cp_model_presolve = True
        solver.parameters.symmetry_level = 2
        solver.parameters.interleave_search = True  # Interleave different search strategies
        solver.parameters.share_objective_bounds = True  # Share bounds between workers
        solver.parameters.share_level_zero_bounds = True  # Share bounds at root level
        
        # Disable single-threaded optimizations to force parallel execution
        solver.parameters.optimize_with_core = False
        solver.parameters.optimize_with_max_hs = False
        
        # Force longer preprocessing to utilize more CPU
        solver.parameters.cp_model_probing_level = 2
        
        # Log solver configuration on first run
        if solution_number == 0:
            logging.info(f"Solver configured: {num_workers} parallel workers, portfolio search enabled")
        
        logging.info(f"Starting CP-SAT solver (max {max_time_seconds}s, seed {solver.parameters.random_seed})...")
        status = solver.Solve(model)
        
        elapsed = time.time() - start_time
        logging.info(f"Solve completed in {elapsed:.2f}s: {solver.StatusName(status)}")
        
        if status not in [cp_model.OPTIMAL, cp_model.FEASIBLE]:
            logging.warning(f"No solution found!")
            return None
        
        # === EXTRACT SOLUTION ===
        assignments = []
        
        for student in students:
            for (week, day, start_idx), var in lesson_vars[student.user_id].items():
                if solver.Value(var):
                    assignment = Assignment(
                        user_id=student.user_id,
                        week_number=week,
                        day_of_week=day,
                        start_time=self.time_slots[start_idx],
                        duration_minutes=student.lesson_duration_minutes
                    )
                    assignments.append(assignment)
        
        # Calculate normalized score (0.0 to 1.0)
        raw_score = solver.ObjectiveValue() if objective_terms else 0
        
        # Estimate maximum possible score for normalization
        max_possible_score = self._estimate_max_score(students)
        normalized_score = min(1.0, raw_score / max_possible_score) if max_possible_score > 0 else 0.5
        
        logging.info(f"Found solution with {len(assignments)} assignments, score: {normalized_score:.4f}")
        
        solution = Solution(
            name=f"Solution {solution_number + 1}",
            score=round(normalized_score, 4),
            assignments=assignments,
            unscheduled_students=[]
        )
        
        return solution

    def _estimate_max_score(self, students: List[Student]) -> float:
        """Estimate maximum possible objective score for normalization."""
        # Rough estimate based on perfect scenario
        total_lessons = sum(s.lessons_per_n_weeks * self.data.metadata.n_weeks for s in students)
        avg_priority = sum(s.priority_score for s in students) / len(students) if students else 5
        avg_duration_slots = 4  # Approximate

        max_preferred = total_lessons * avg_duration_slots * self.reward_preferred_slot * avg_priority
        max_availability = total_lessons * 10 * self.reward_availability_match * avg_priority  # Max score 10
        max_early = total_lessons * self.reward_early_start * 100
        # Compactness is now penalty-based: assume worst case is 0 penalty (no gaps)
        # Best case is no gaps = 0 penalty, worst case can't be easily estimated as positive
        max_compact = 0  # Compactness now uses negative penalties for gaps, contributes 0 to max in best case
        max_consistency = (total_lessons // 2) * self.reward_weekly_consistency * 100 * avg_priority  # Pairs of lessons

        # New reward estimations
        # Minimize days: estimate max days used = num_weeks * num_days_of_week
        max_days_available = self.data.metadata.n_weeks * len(self.settings.days_of_week)
        max_minimize_days = max_days_available * self.reward_minimize_days * 10

        # Evenly spread: estimate lessons per day if perfectly distributed
        available_days = len(self.settings.days_of_week) * self.data.metadata.n_weeks
        target_per_day = total_lessons / available_days if available_days > 0 else 1
        max_evenly_spread = total_lessons * self.reward_evenly_spread * 10 * max(1, int(target_per_day))

        # Min lessons per day: estimate how many days could meet threshold
        days_meeting_threshold = min(max_days_available, total_lessons // max(1, self.reward_min_lessons_threshold))
        max_min_lessons_per_day = days_meeting_threshold * self.reward_min_lessons_per_day * 10

        return (max_preferred + max_availability + max_early + max_compact + max_consistency +
                max_minimize_days + max_evenly_spread + max_min_lessons_per_day)
