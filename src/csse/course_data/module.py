from dataclasses import dataclass, field

# Project level imports
from .module_item import ModuleItem
from .value_types import CompletionType, WorkflowState


@dataclass
class Prerequisite:
    """A module that must be completed before the module holding this prerequisite

    Attributes:
        title (str): The other module's title
        module_id (str): The <identifierref> pointing to the other module's identifier
    """
    title: str
    module_id: str


@dataclass
class CompletionRequirement:
    """What a student must do with an item to complete the module holding this requirement

    Attributes:
        type (CompletionType): The kind of requirement (must_view, min_score, etc.)
        item_id (str): The <identifierref> pointing to a ModuleItem's identifier
        min_score (float | None): Minimum score, only for the "min_score" type
        min_percentage (float | None): Minimum percentage, only for the "min_percentage" type
    """
    type: CompletionType
    item_id: str
    min_score: float | None = None
    min_percentage: float | None = None


@dataclass
class Module:
    """Represents a course module as derived from the XML

    Serves as a data structure that gets accessed by other programs to retrieve
    module specific information and store changes made by the user

    Attributes:
        identifier (str): Canvas' internal identifier
        title (str): Module title text
        workflow_state (WorkflowState): "active"/"unpublished" module state
        position (int): Relative position of module in course from top to bottom view in Canvas UI, starts at 1 (top)
        locked (bool): Whether or not the module is locked from access
        items (list[ModuleItem]): The module items contained by the module

        require_sequential_progress (bool | None): Whether items must be completed in order (optional)
        unlock_at (str | None): Date and time in which the module unlocks at (optional)
        requirement_count (int | None): Sets "complete all"/"complete one" module status (optional)
        prerequisites (list[Prerequisite]): Modules that must be completed before this one (optional)
        completion_requirements (list[CompletionRequirement]): What must be done with items to complete this module (optional)
    """
    identifier: str
    title: str
    workflow_state: WorkflowState
    position: int
    locked: bool
    items: list[ModuleItem] = field(default_factory=list)

    require_sequential_progress: bool | None = None
    unlock_at: str | None = None
    requirement_count: int | None = None
    prerequisites: list[Prerequisite] = field(default_factory=list)
    completion_requirements: list[CompletionRequirement] = field(default_factory=list)
