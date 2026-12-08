# For parsing the Canvas XML files
import xml.etree.ElementTree as ET

# For reading info from the HTML files
import html
import re

from pathlib import Path
from typing import cast

# Project specific imports
from ..course_data.course import Course
from ..course_data.module import Module, Prerequisite, CompletionRequirement
from ..course_data.module_item import ModuleItem
from ..course_data.page import Page
from ..course_data.resource import Resource
from ..course_data.value_types import CompletionType, ContentType, WorkflowState


# Required namespaces
CANVAS_NS = {"c": "http://canvas.instructure.com/xsd/cccv1p0"}
MANIFEST_NS = {"m": "http://www.imsglobal.org/xsd/imsccv1p1/imscp_v1p1"}

# Locations of the files inside an extracted course folder
COURSE_SETTINGS_FILE = Path("course_settings") / "course_settings.xml"
MODULE_META_FILE = Path("course_settings") / "module_meta.xml"
MANIFEST_FILE = Path("imsmanifest.xml")
WIKI_DIR = Path("wiki_content")


def parse_course(course_dir: Path) -> Course:
    """
    Parses an extracted course folder into a Course

    Args:
        course_dir (Path): Path to the extracted course folder (the one containing imsmanifest.xml)

    Returns:
        A Course with its modules, resources, and pages filled in
    """

    return Course(
        course_name=_parse_course_name(course_dir),
        folder_path=course_dir,
        modules=    parse_modules(course_dir / MODULE_META_FILE),
        resources=  parse_resources(course_dir / MANIFEST_FILE),
        pages=      parse_pages(course_dir),
    )


def _parse_course_name(course_dir: Path) -> str:
    """
    Returns the course title from course_settings.xml

    Args:
        course_dir (Path): Path to the extracted course folder

    Returns:
        The course title
    """

    return _req_text(ET.parse(course_dir / COURSE_SETTINGS_FILE).getroot(), "title")


# --------------------------------------#
# Funcitons for parsing imsmanifest.xml #
# --------------------------------------#

def parse_resources(manifest_path: Path) -> dict[str, Resource]:
    """
    Parses every <resource> in imsmanifest.xml

    Args:
        manifest_path (Path): Path to imsmanifest.xml

    Returns:
        A dict of Resources keyed by their identifier
    """

    # Grab the manifest element itself, which is basically the whole file
    root = ET.parse(manifest_path).getroot()   # <manifest>
    resources: dict[str, Resource] = {}

    # Store each of the <resource>'s in <resources>
    for resource_el in root.findall("m:resources/m:resource", MANIFEST_NS):
        resource = Resource(
            identifier=_req_attr(resource_el, "identifier"),
            type=      _req_attr(resource_el, "type"),
            href=       resource_el.get("href"),
        )
        resources[resource.identifier] = resource

    return resources


# --------------------------------------#
# Functions for parsing module_meta.xml #
# --------------------------------------#

def parse_modules(module_meta_path: Path) -> list[Module]:
    """
    Parses every module (and its items) in module_meta.xml

    Args:
        module_meta_path (Path): Path to course_settings/module_meta.xml

    Returns:
        The list of Modules sorted by position (empty if the course has no modules file)
    """

    # Potential edge case: there's no modules page
    if not module_meta_path.exists():
        return []

    # Find and extract the modules from <modules>
    root = ET.parse(module_meta_path).getroot()
    modules = [_parse_module(module_el) for module_el in root.findall("c:module", CANVAS_NS)]

    # They should be in order, but just in case, sort by position
    return sorted(modules, key=lambda module: module.position)


def _parse_module(module_el: ET.Element) -> Module:
    """
    Parses a single <module> element

    Args:
        module_el (ET.Element): The <module> element

    Returns:
        The Module with its items, prerequisites, and completion requirements
    """

    module = Module(
        identifier=                 _req_attr(module_el, "identifier"),
        title=                      _req_text(module_el, "title"),
        workflow_state=             cast(WorkflowState, _req_text(module_el, "workflow_state")),
        position=                   int(_req_text(module_el, "position")),
        locked=                     _req_text(module_el, "locked") == "true",
        require_sequential_progress=_opt_bool(module_el, "require_sequential_progress"),
        unlock_at=                  _opt_text(module_el, "unlock_at"),
        requirement_count=          _opt_int(module_el, "requirement_count"),
    )

    # Fetch and store all the items within the module
    items = [_parse_item(item_el) for item_el in module_el.findall("c:items/c:item", CANVAS_NS)]
    module.items = sorted(items, key=lambda item: item.position)

    # Fetch and store all prereqs, if any
    for prereq_el in module_el.findall("c:prerequisites/c:prerequisite", CANVAS_NS):
        module.prerequisites.append(Prerequisite(
            title=    _req_text(prereq_el, "title"),
            module_id=_req_text(prereq_el, "identifierref"),
        ))

    # Fetch and store all completion requirements, if any
    for req_el in module_el.findall("c:completionRequirements/c:completionRequirement", CANVAS_NS):
        module.completion_requirements.append(CompletionRequirement(
            type=          cast(CompletionType, _req_attr(req_el, "type")),
            item_id=       _req_text(req_el, "identifierref"),
            min_score=     _opt_float(req_el, "min_score"),
            min_percentage=_opt_float(req_el, "min_percentage"),
        ))

    return module


def _parse_item(item_el: ET.Element) -> ModuleItem:
    """
    Parses a single <item> element inside a module's <items> and stores the data into as a ModuleItem

    Args:
        item_el (ET.Element): The <item> element

    Returns:
        The ModuleItem object
    """

    return ModuleItem(
        identifier=                   _req_attr(item_el, "identifier"),
        content_type=                 cast(ContentType, _req_text(item_el, "content_type")),
        workflow_state=               cast(WorkflowState, _req_text(item_el, "workflow_state")),
        title=                        _req_text(item_el, "title"),
        position=                     int(_req_text(item_el, "position")),
        indent=                       int(_req_text(item_el, "indent")),
        new_tab=                      _opt_bool(item_el, "new_tab"),
        link_settings_json=           _opt_text(item_el, "link_settings_json"),
        resource_id=                  _opt_text(item_el, "identifierref"),
        url=                          _opt_text(item_el, "url"),
        global_identifierref=         _opt_text(item_el, "global_identifierref"),
        lti_resource_link_lookup_uuid=_opt_text(item_el, "lti_resource_link_lookup_uuid"),
    )


# ------------------------------------------#
# Functions for parsing wiki_content/*.html #
# ------------------------------------------#

# Regex to help find tags
_TITLE_RE = re.compile(r"<title>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_META_RE = re.compile(r'<meta\s+name="([^"]+)"\s+content="([^"]*)"', re.IGNORECASE)


def parse_pages(course_dir: Path) -> dict[str, Page]:
    """
    Parses the <head> of every page in wiki_content/, including pages not in any module

    Args:
        course_dir (Path): Path to the extracted course folder

    Returns:
        A dict of Pages keyed by their identifier (empty if the course has no pages)
    """

    # Fetch the wiki_content folder
    wiki_dir = course_dir / WIKI_DIR

    if not wiki_dir.is_dir():
        return {}

    pages: dict[str, Page] = {}

    # Specifically fetch and store every page (so every .html file)
    for page_path in sorted(wiki_dir.glob("*.html")):
        head = _read_head(page_path)
        meta = dict(_META_RE.findall(head))

        pages[meta["identifier"]] = Page(
            identifier=    meta["identifier"],
            title=         html.unescape(_req_match(_TITLE_RE, head, page_path).group(1)),
            path=          page_path,
            workflow_state=cast(WorkflowState, meta["workflow_state"]),
        )

    return pages


def _read_head(page_path: Path) -> str:
    """
    Returns the text of a page's file up to the start of its <body>

    Args:
        page_path (Path): Path to the page's .html file

    Returns:
        Everything before <body> (the whole file if there is no <body> tag)
    """

    text = page_path.read_text(encoding="utf-8")
    # <body> generally has info inside, so only check the start
    body_start = text.lower().find("<body")

    return text if body_start == -1 else text[:body_start]


# ---------------------------------------------------------------------------
# Helpers: XML child text -> Python values
# ---------------------------------------------------------------------------

def _opt_text(el: ET.Element, tag: str) -> str | None:
    """
    Returns the text of a Canvas-namespaced child tag, or None if missing or empty

    Args:
        el (ET.Element): The parent element
        tag (str): The child tag name, without namespace prefix

    Returns:
        The text, or None for both a missing tag and an empty one (e.g. <new_tab/>)
    """

    text = el.findtext(f"c:{tag}", namespaces=CANVAS_NS)
    return text or None


def _req_text(el: ET.Element, tag: str) -> str:
    """
    Returns the text of a required Canvas-namespaced child tag

    Args:
        el (ET.Element): The parent element
        tag (str): The child tag name, without namespace prefix

    Returns:
        The text

    Raises:
        ValueError: If the tag is missing or empty
    """
    
    text = _opt_text(el, tag)

    if text is None:
        raise ValueError(f"Required <{tag}> missing in element with identifier \"{el.get('identifier')}\"")

    return text


def _req_attr(el: ET.Element, name: str) -> str:
    """
    Returns a required attribute of an element (e.g. identifier="...")

    Args:
        el (ET.Element): The element
        name (str): The attribute name

    Returns:
        The attribute value

    Raises:
        ValueError: If the attribute is missing
    """
    value = el.get(name)

    if value is None:
        raise ValueError(f"Required attribute \"{name}\" missing on <{el.tag}>")

    return value


def _req_match(pattern: re.Pattern[str], text: str, page_path: Path) -> re.Match[str]:
    """
    Returns the first match of a pattern in a page's text

    Args:
        pattern (re.Pattern[str]): The compiled regex to search with
        text (str): The text to search
        page_path (Path): The page being read, for the error message

    Returns:
        The match

    Raises:
        ValueError: If there is no match
    """
    match = pattern.search(text)

    if match is None:
        raise ValueError(f"Pattern {pattern.pattern!r} not found in \"{page_path.name}\"")

    return match


def _opt_bool(el: ET.Element, tag: str) -> bool | None:
    text = _opt_text(el, tag)
    return None if text is None else text == "true"


def _opt_int(el: ET.Element, tag: str) -> int | None:
    text = _opt_text(el, tag)
    return None if text is None else int(text)


def _opt_float(el: ET.Element, tag: str) -> float | None:
    text = _opt_text(el, tag)
    return None if text is None else float(text)
