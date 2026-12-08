from dataclasses import dataclass, field
from pathlib import Path

# Project level imports
from .module import Module
from .page import Page
from .resource import Resource


@dataclass
class Course:
    """Represents a course as a container of modules and its subitems

    Serves as a data structure that gets accessed by other programs to retrieve
    course specific information and store changes made by the user

    Attributes:
        course_name (str): The name of the course
        folder_path (Path): The Path object that links this object to the course folder
        modules (list[Module]): The list of modules for the course
        resources (dict[str, Resource]): Every manifest resource, keyed by identifier
        pages (dict[str, Page]): Every page in wiki_content/, keyed by identifier (includes pages not in any module)
    """
    course_name: str
    folder_path: Path
    modules: list[Module] = field(default_factory=list)
    resources: dict[str, Resource] = field(default_factory=dict)
    pages: dict[str, Page] = field(default_factory=dict)
