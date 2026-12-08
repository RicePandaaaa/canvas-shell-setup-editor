"""Tests for xml_parser against the public domain sample export

The sample is gitignored like every other course in pipeline/, so these tests are skipped
when it has not been extracted (run `uv run csse` first to extract it from its .imscc).
"""
from collections import Counter

import pytest

from csse.course_data.course import Course
from csse.parsing.xml_parser import parse_course, parse_modules
from csse.paths import ROOT


SAMPLE_DIR = ROOT / "pipeline" / "03_extracted_files" / "nurcj4130-prep-site-e-export"

pytestmark = pytest.mark.skipif(not SAMPLE_DIR.is_dir(), reason=f"Sample export not extracted at {SAMPLE_DIR}")


@pytest.fixture(scope="module")
def course() -> Course:
    # Parsed once and shared by every test in this file
    return parse_course(SAMPLE_DIR)


def _all_items(course: Course):
    return [item for module in course.modules for item in module.items]


# ---------------------------------------------------------------------------
# Course level
# ---------------------------------------------------------------------------

def test_course_name(course):
    assert course.course_name == "nurcj4130 Prep Site E"


def test_counts(course):
    assert len(course.modules) == 6
    assert len(_all_items(course)) == 20
    assert len(course.resources) == 24
    assert len(course.pages) == 9


# ---------------------------------------------------------------------------
# Modules
# ---------------------------------------------------------------------------

def test_modules_in_position_order(course):
    assert [module.position for module in course.modules] == [1, 2, 3, 4, 5, 6]


def test_module_titles_kept_exactly(course):
    # Double and trailing spaces are really in the template, and must survive parsing
    assert [module.title for module in course.modules] == [
        "Getting Started",
        "Week 1: Topic for the week",
        "Week 2:  Topic for Week",
        "Week 3:  Topic for Week ",
        "Week 4:  Topic for Week ",
        "Week 5:  Topic for Week ",
    ]


def test_module_optional_fields(course):
    getting_started, week_1 = course.modules[0], course.modules[1]

    # <require_sequential_progress> is missing on the first module, present on the rest
    assert getting_started.require_sequential_progress is None
    assert week_1.require_sequential_progress is False

    # Tags this export never uses
    for module in course.modules:
        assert module.locked is False
        assert module.unlock_at is None
        assert module.requirement_count is None
        assert module.prerequisites == []
        assert module.completion_requirements == []


# ---------------------------------------------------------------------------
# Module items
# ---------------------------------------------------------------------------

def test_items_in_position_order(course):
    for module in course.modules:
        positions = [item.position for item in module.items]
        assert positions == list(range(1, len(positions) + 1))


def test_item_content_types(course):
    counts = Counter(item.content_type for item in _all_items(course))

    assert counts == {
        "ContextModuleSubHeader": 10,
        "WikiPage": 7,
        "Quizzes::Quiz": 2,
        "Attachment": 1,
    }


def test_week_1_item_order(course):
    week_1 = course.modules[1]

    assert [(item.content_type, item.title) for item in week_1.items] == [
        ("ContextModuleSubHeader", "Content"),
        ("WikiPage", "Week 1: Topic "),
        ("ContextModuleSubHeader", "Assignments"),
        ("Quizzes::Quiz", "Unnamed Quiz"),
        ("Attachment", "The Firm of the Future.pdf"),
        ("WikiPage", "Upcoming Week 2"),
        ("Quizzes::Quiz", "Practice Quiz #1"),
    ]


def test_text_headers_have_no_resource(course):
    headers = [item for item in _all_items(course) if item.content_type == "ContextModuleSubHeader"]

    assert all(header.resource_id is None for header in headers)


def test_non_header_items_have_a_resource(course):
    others = [item for item in _all_items(course) if item.content_type != "ContextModuleSubHeader"]

    for item in others:
        assert item.resource_id in course.resources, f"{item.title!r} points to a missing resource"


def test_empty_new_tab_is_none(course):
    # The last four Week 1 items are written as <new_tab/>; the first three as <new_tab>false</new_tab>
    week_1 = course.modules[1]

    assert [item.new_tab for item in week_1.items] == [False, False, False, None, None, None, None]


def test_missing_optional_item_tags_are_none(course):
    for item in _all_items(course):
        assert item.link_settings_json is None   # Older export, no <link_settings_json>
        assert item.url is None
        assert item.global_identifierref is None
        assert item.lti_resource_link_lookup_uuid is None


def test_unpublished_item(course):
    unpublished = [item.title for item in _all_items(course) if item.workflow_state == "unpublished"]

    assert unpublished == ["Upcoming Week 2"]


# ---------------------------------------------------------------------------
# Resources
# ---------------------------------------------------------------------------

def test_resources_without_href(course):
    # Quizzes and external tools have no href attribute in the manifest
    missing_href = {res.identifier: res.type for res in course.resources.values() if res.href is None}

    assert missing_href == {
        "gc73d58360ffb357dd93f43dac176d1cc": "imsqti_xmlv1p2/imscc_xmlv1p1/assessment",
        "g979b4be1d7a6d9dfa90483d4b236e680": "imsqti_xmlv1p2/imscc_xmlv1p1/assessment",
        "gf0d3aa7080d28bbd0d30db51f8baeec3": "imsbasiclti_xmlv1p0",
    }


def test_resource_href(course):
    intro = course.resources["g9a86cf35fb18011f34c143fd81663048"]

    assert intro.type == "webcontent"
    assert intro.href == "wiki_content/introduction-to-course-number-and-name.html"


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

def test_every_page_item_links_to_a_page(course):
    page_items = [item for item in _all_items(course) if item.content_type == "WikiPage"]

    for item in page_items:
        page = course.pages[item.resource_id]
        assert page.path.is_file()
        assert page.title == item.title


def test_page_matches_its_resource(course):
    # A page's identifier is its resource's identifier, and the resource's href is the page's file
    for page in course.pages.values():
        resource = course.resources[page.identifier]
        assert course.folder_path / resource.href == page.path


def test_unlinked_pages(course):
    linked_ids = {item.resource_id for item in _all_items(course)}
    unlinked = sorted(page.path.name for page in course.pages.values() if page.identifier not in linked_ids)

    assert unlinked == ["grading-framework.html", "imc-411-0-weekly-overview-sheets.html"]


def test_page_head_values(course):
    intro = course.pages["g9a86cf35fb18011f34c143fd81663048"]

    assert intro.title == "Introduction to Course Number and Name"
    assert intro.workflow_state == "active"
    assert intro.path == SAMPLE_DIR / "wiki_content" / "introduction-to-course-number-and-name.html"


def test_unpublished_page(course):
    unpublished = [page.path.name for page in course.pages.values() if page.workflow_state == "unpublished"]

    assert unpublished == ["upcoming-week-2.html"]


# ---------------------------------------------------------------------------
# Edge cases (not from the sample; built in a temporary folder)
# ---------------------------------------------------------------------------

def test_missing_module_meta_gives_no_modules(tmp_path):
    assert parse_modules(tmp_path / "module_meta.xml") == []


def test_missing_required_tag_raises(tmp_path):
    bad_file = tmp_path / "module_meta.xml"
    bad_file.write_text(
        '<modules xmlns="http://canvas.instructure.com/xsd/cccv1p0">'
        '<module identifier="m1"><workflow_state>active</workflow_state></module>'
        '</modules>'
    )

    with pytest.raises(ValueError, match="title"):
        parse_modules(bad_file)
