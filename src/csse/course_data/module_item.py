from dataclasses import dataclass

# Project level imports
from .value_types import ContentType, WorkflowState


@dataclass
class ModuleItem:
    """Represents a single item inside a module, as derived from the XML

    Serves as a data structure that gets accessed by other programs to retrieve
    item specific information and store changes made by the user

    Attributes:
        identifier (str): Canvas' internal identifier for the item
        content_type (ContentType): Kind of item (page, file, quiz, text header, etc.)
        workflow_state (WorkflowState): "active"/"unpublished" item state
        title (str): Item title text
        position (int): Position of the item within its module, starts at 1 (top)
        indent (int): Indentation level shown in the Canvas UI, starts at 0

        new_tab (bool | None): Whether the item opens in a new tab; None when the tag is empty
        link_settings_json (str | None): JSON text for link display settings (missing in older exports)
        resource_id (str | None): The <identifierref> pointing to a resource in imsmanifest.xml; None for text sub-headers
        url (str | None): Web address, for external URLs and tools only
        global_identifierref (str | None): For external tools from another course only
        lti_resource_link_lookup_uuid (str | None): For some external tools only
    """
    identifier: str
    content_type: ContentType
    workflow_state: WorkflowState
    title: str
    position: int
    indent: int

    new_tab: bool | None = None
    link_settings_json: str | None = None
    resource_id: str | None = None
    url: str | None = None
    global_identifierref: str | None = None
    lti_resource_link_lookup_uuid: str | None = None
