"""
Data models for the timetable solver.
Represents the JSON structure from the WordPress plugin.
"""

from dataclasses import dataclass, field
from typing import List, Literal, Optional
from datetime import datetime


@dataclass
class Metadata:
    """Metadata about the timetable export."""
    exported_at: str  # Timestamp
    total_students: int
    n_weeks: int
    schedule_start_date: str  # YYYY-MM-DD

    @staticmethod
    def from_dict(data: dict, n_weeks: int, total_students: int) -> 'Metadata':
        return Metadata(
            exported_at=data.get('export_timestamp', ''),
            total_students=total_students,
            n_weeks=n_weeks,
            schedule_start_date=data.get('schedule_start_date', '')
        )


@dataclass
class Settings:
    """Timetable settings defining the time grid."""
    start_time: str  # HH:MM
    end_time: str  # HH:MM
    interval_minutes: int
    min_lesson_duration: int
    max_lesson_duration: int
    n_weeks: int
    schedule_start_date: str
    days_of_week: List[str]

    @staticmethod
    def from_dict(data: dict) -> 'Settings':
        # Default days of week if not provided
        default_days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        
        return Settings(
            start_time=data['start_time'],
            end_time=data['end_time'],
            interval_minutes=data['interval_minutes'],
            min_lesson_duration=data['min_lesson_duration'],
            max_lesson_duration=data['max_lesson_duration'],
            n_weeks=data['n_weeks'],
            schedule_start_date=data.get('schedule_start_date', ''),
            days_of_week=data.get('days_of_week', default_days)
        )


@dataclass
class AdminAvailability:
    """A single admin availability time slot."""
    week_number: int
    day_of_week: str
    time_slot: str  # HH:MM:SS

    @staticmethod
    def from_dict(data: dict) -> 'AdminAvailability':
        return AdminAvailability(
            week_number=int(data['week_number']),  # Convert string to int
            day_of_week=data['day_of_week'],
            time_slot=data['time_slot']
        )


@dataclass
class StudentAvailability:
    """A single student availability time slot with preference."""
    week_number: int
    day_of_week: str
    time_slot: str  # HH:MM:SS
    preference_type: Literal['preferred', 'available']

    @staticmethod
    def from_dict(data: dict) -> 'StudentAvailability':
        return StudentAvailability(
            week_number=int(data['week_number']),  # Convert string to int
            day_of_week=data['day_of_week'],
            time_slot=data['time_slot'],
            preference_type=data['preference_type']
        )


@dataclass
class Student:
    """Student information and availability."""
    user_id: int
    priority_score: int  # 1-10
    lessons_per_n_weeks: int
    lesson_duration_minutes: int
    availability: List[StudentAvailability] = field(default_factory=list)

    @staticmethod
    def from_dict(data: dict) -> 'Student':
        # Extract lesson preferences from nested object
        lesson_prefs = data.get('lesson_preferences', {})
        
        return Student(
            user_id=data['user_id'],
            priority_score=data.get('priority_score', 5),  # Default to 5 if missing
            lessons_per_n_weeks=int(lesson_prefs.get('lessons_per_n_weeks', 1)),
            lesson_duration_minutes=int(lesson_prefs.get('lesson_duration_minutes', 45)),
            availability=[
                StudentAvailability.from_dict(slot) 
                for slot in data.get('availability', [])
            ]
        )


@dataclass
class TimetableData:
    """Complete timetable export data."""
    metadata: Metadata
    settings: Settings
    admin_availability: List[AdminAvailability] = field(default_factory=list)
    students: List[Student] = field(default_factory=list)

    @staticmethod
    def from_dict(data: dict) -> 'TimetableData':
        # Parse settings first to get n_weeks
        settings = Settings.from_dict(data['settings'])
        students_list = [
            Student.from_dict(student) 
            for student in data.get('students', [])
        ]
        
        # Create metadata from available data
        metadata = Metadata.from_dict(
            data,
            n_weeks=settings.n_weeks,
            total_students=len(students_list)
        )
        
        return TimetableData(
            metadata=metadata,
            settings=settings,
            admin_availability=[
                AdminAvailability.from_dict(slot) 
                for slot in data.get('admin_availability', [])
            ],
            students=students_list
        )


@dataclass
class UnscheduledStudent:
    """A student who could not be scheduled."""
    user_id: int
    reason: str
    original_lessons: Optional[int] = field(default=None)  # Original requested lessons
    reduced_to: Optional[int] = field(default=None)  # Reduced to this many lessons (if applicable)

    def to_dict(self) -> dict:
        result = {
            'user_id': self.user_id,
            'reason': self.reason
        }
        if self.original_lessons is not None and self.reduced_to is not None:
            result['original_lessons_requested'] = self.original_lessons
            result['reduced_to'] = self.reduced_to
        return result


@dataclass
class Assignment:
    """A scheduled lesson assignment."""
    user_id: int
    week_number: int
    day_of_week: str
    start_time: str  # HH:MM:SS
    duration_minutes: int

    def to_dict(self) -> dict:
        return {
            'user_id': self.user_id,
            'week_number': self.week_number,
            'day_of_week': self.day_of_week,
            'start_time': self.start_time,
            'duration_minutes': self.duration_minutes
        }


@dataclass
class Solution:
    """A complete timetable solution."""
    name: str
    score: float  # 0.0 to 1.0
    assignments: List[Assignment] = field(default_factory=list)
    unscheduled_students: List[UnscheduledStudent] = field(default_factory=list)

    def to_dict(self) -> dict:
        result = {
            'name': self.name,
            'score': self.score,
            'assignments': [assignment.to_dict() for assignment in self.assignments]
        }
        # Only include unscheduled_students if there are any
        if self.unscheduled_students:
            result['unscheduled_students'] = [
                student.to_dict() for student in self.unscheduled_students
            ]
        return result


@dataclass
class SolutionSet:
    """Collection of multiple solutions for import."""
    solutions: List[Solution] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            'solutions': [solution.to_dict() for solution in self.solutions]
        }
