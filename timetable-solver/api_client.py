"""
API client for communicating with WordPress CB Timetable plugin.
Handles fetching timetable data and uploading solutions.
"""

import requests
from requests.auth import HTTPBasicAuth
from typing import Dict, Any
import json

from models import TimetableData, SolutionSet


class TimetableAPIClient:
    """Client for WordPress CB Timetable REST API."""

    def __init__(self, base_url: str, username: str, password: str, use_https: bool = False):
        """
        Initialize the API client.

        Args:
            base_url: Base URL (e.g., 'student-manager.local')
            username: WordPress username for Basic Auth
            password: WordPress password for Basic Auth
            use_https: Whether to use HTTPS (default: False)
        """
        protocol = "https" if use_https else "http"
        self.base_url = f"{protocol}://{base_url}"
        self.auth = HTTPBasicAuth(username, password)
        self.export_endpoint = f"{self.base_url}/wp-json/cb-timetable/v1/export"
        self.import_endpoint = f"{self.base_url}/wp-json/cb-timetable/v1/import"

    def fetch_timetable_data(self) -> TimetableData:
        """
        Fetch timetable data from the WordPress plugin.

        Returns:
            TimetableData object with all students, admin availability, and settings

        Raises:
            requests.exceptions.RequestException: If the API request fails
            ValueError: If the response JSON is invalid
        """
        try:
            print(f"Fetching timetable data from {self.export_endpoint}...")
            response = requests.get(
                self.export_endpoint,
                auth=self.auth,
                timeout=30,
                headers={"User-Agent": "Mozilla/5.0"}
            )
            response.raise_for_status()
            data = response.json()
            print(f"Successfully fetched data for {len(data.get('students', []))} students")
            return TimetableData.from_dict(data)
        except requests.exceptions.HTTPError as e:
            print(f"HTTP Error: {e}")
            print(f"Response: {e.response.text}")
            raise
        except requests.exceptions.RequestException as e:
            print(f"Request failed: {e}")
            raise
        except (KeyError, ValueError) as e:
            print(f"Invalid JSON structure: {e}")
            raise ValueError(f"Failed to parse timetable data: {e}")

    def upload_solutions(self, solution_set: SolutionSet) -> Dict[str, Any]:
        """
        Upload solutions back to the WordPress plugin.

        Args:
            solution_set: SolutionSet containing all generated solutions

        Returns:
            Response data from the server

        Raises:
            requests.exceptions.RequestException: If the API request fails
        """
        try:
            payload = solution_set.to_dict()
            print(f"Uploading {len(solution_set.solutions)} solutions to {self.import_endpoint}...")
            response = requests.post(
                self.import_endpoint,
                auth=self.auth,
                json=payload,
                headers={
                    'Content-Type': 'application/json',
                    'User-Agent': 'Mozilla/5.0'
                },
                timeout=60
            )
            response.raise_for_status()
            result = response.json()
            print(f"Successfully uploaded solutions")
            return result
        except requests.exceptions.HTTPError as e:
            print(f"HTTP Error: {e}")
            print(f"Response: {e.response.text}")
            raise
        except requests.exceptions.RequestException as e:
            print(f"Upload failed: {e}")
            raise


def load_config(config_path: str = 'config.yaml') -> Dict[str, Any]:
    """
    Load configuration from YAML file.

    Args:
        config_path: Path to config.yaml file

    Returns:
        Configuration dictionary
    """
    import yaml
    
    try:
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
        return config
    except FileNotFoundError:
        raise FileNotFoundError(f"Config file not found: {config_path}")
    except yaml.YAMLError as e:
        raise ValueError(f"Invalid YAML in config file: {e}")
