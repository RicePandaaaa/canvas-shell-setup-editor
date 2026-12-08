from dataclasses import dataclass
from pathlib import Path

# Project level imports
from .value_types import WorkflowState


@dataclass
class Page:
    """Represents a Canvas page (wiki page) as derived from its HTML file in wiki_content/

    Only stores where the page lives and what its <head> says. The body HTML is read
    from the file when needed, so the file on disk stays the source of truth.

    Attributes:
        identifier (str): From <meta name="identifier">; same as the page's Resource identifier
        title (str): From <title>
        path (Path): Absolute path to the page's .html file
        workflow_state (WorkflowState): From <meta name="workflow_state">, "active"/"unpublished"
    """
    identifier: str
    title: str
    path: Path
    workflow_state: WorkflowState
