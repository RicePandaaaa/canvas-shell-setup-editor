from dataclasses import dataclass, field
from pathlib import Path

# Project level imports
from .module import Module


@dataclass
class Course:
    """Represents a course as a container of modules and its subitems

    Serves as a data structure that gets accessed by other programs to retrieve
    course specific information and store changes made by the user

    Attributes:
        course_name (str): The name of the course
        folder_path (Path): The Path object that links this object to the course folder
        modules (list[Module]): The list of modules for the course
    """
    course_name: str
    folder_path: Path
    modules: list[Module] = field(default_factory=list)
