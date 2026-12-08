"""Tests for the .imscc packaging helpers in imscc_packaging.

Unlike test_xml_parser, these tests build their own tiny fake "extracted course
folder" inside tmp_path, so they never touch the real pipeline/ data and run
without `uv run csse` having been executed first.
"""
import os
import zipfile

import pytest

from csse.parsing.imscc_packaging import package_to_zip, zip_to_imscc


COURSE = "my-course"

# package_to_zip appends "_EDITED" so a finished shell is never confused with the
# raw .zip in the pipeline (see the real pipeline/04_finished_zip output). The
# tests must expect that suffix.
ZIP_NAME = f"{COURSE}_EDITED.zip"
IMSCC_NAME = f"{COURSE}_EDITED.imscc"

MANIFEST = "imsmanifest.xml"
MANIFEST_CONTENT = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<manifest identifier="my-course" xmlns="http://www.imsglobal.org/xsd/imscp_v1p1">\n'
    '  <metadata>\n'
    '    <schema>IMS Content</schema>\n'
    '  </metadata>\n'
    '</manifest>\n'
)

SETTINGS_DIR = "course_settings"
CONTEXT = "course_settings/context.xml"
CONTEXT_CONTENT = '<?xml version="1.0"?><context><course_id>123</course_id></context>\n'

# A nested, binary-ish file to prove non-text bytes survive the round-trip too
BINARY = "web_resources/asset.bin"
BINARY_CONTENT = os.urandom(512)


@pytest.fixture
def extract_dir(tmp_path) -> tuple:
    """Build a fake extracted course folder and return (extract_dir, out_zip_dir).

    The output dir is a SIBLING of the extract dir (mirroring the real pipeline,
    where 03_extracted_files and 04_finished_zip sit side by side). If the output
    dir were nested inside the extract dir, package_to_zip would treat it as
    another course folder and zip it too.

    Layout mirrors a real extraction: every file lives at the archive root,
    NOT nested under a parent folder.

        parent/
          03_extracted_files/
            my-course/
              imsmanifest.xml
              course_settings/context.xml
              web_resources/asset.bin
          04_finished_zip/
    """
    parent = tmp_path / "pipeline"
    extract_dir = parent / "03_extracted_files"
    course = extract_dir / COURSE
    out_zip_dir = parent / "04_finished_zip"
    (course / SETTINGS_DIR).mkdir(parents=True)
    (course / "web_resources").mkdir(parents=True)
    out_zip_dir.mkdir(parents=True)

    (course / MANIFEST).write_text(MANIFEST_CONTENT, encoding="utf-8")
    (course / CONTEXT).write_text(CONTEXT_CONTENT, encoding="utf-8")
    (course / BINARY).write_bytes(BINARY_CONTENT)

    return extract_dir, out_zip_dir


# ---------------------------------------------------------------------------
# package_to_zip
# ---------------------------------------------------------------------------

def test_package_to_zip_creates_one_zip(extract_dir):
    extract_dir, out_zip_dir = extract_dir

    package_to_zip(extract_dir=extract_dir, fin_zip_dir=out_zip_dir)

    zips = sorted(out_zip_dir.glob("*.zip"))
    assert [z.name for z in zips] == [ZIP_NAME]


def test_package_to_zip_contents_at_root_not_nested(extract_dir):
    extract_dir, out_zip_dir = extract_dir

    package_to_zip(extract_dir=extract_dir, fin_zip_dir=out_zip_dir)

    with zipfile.ZipFile(out_zip_dir / ZIP_NAME) as zf:
        names = set(zf.namelist())

    # Entries live at the archive root, not nested under the folder name
    assert MANIFEST in names
    assert CONTEXT in names
    assert BINARY in names
    assert not any(name.startswith(f"{COURSE}/") for name in names), (
        f"entries are nested under the folder: {names}"
    )


def test_package_to_zip_round_trips_every_file(extract_dir):
    extract_dir, out_zip_dir = extract_dir

    package_to_zip(extract_dir=extract_dir, fin_zip_dir=out_zip_dir)

    originals = {
        MANIFEST: (extract_dir / COURSE / MANIFEST).read_bytes(),
        CONTEXT: (extract_dir / COURSE / CONTEXT).read_bytes(),
        BINARY: (extract_dir / COURSE / BINARY).read_bytes(),
    }

    with zipfile.ZipFile(out_zip_dir / ZIP_NAME) as zf:
        names = set(zf.namelist())
        for rel, expected in originals.items():
            assert rel in names, f"{rel} missing from zip"
            assert zf.read(rel) == expected, f"{rel} content did not round-trip"


def test_package_to_zip_skips_existing(extract_dir, capsys):
    extract_dir, out_zip_dir = extract_dir

    target = out_zip_dir / ZIP_NAME
    # Pre-create the zip with sentinel content that must survive untouched
    sentinel = b"DO-NOT-OVERWRITE"
    target.write_bytes(sentinel)

    package_to_zip(extract_dir=extract_dir, fin_zip_dir=out_zip_dir)

    # Still exactly one zip, and its bytes are unchanged
    assert sorted(out_zip_dir.glob("*.zip")) == [target]
    assert target.read_bytes() == sentinel
    # The function announced the skip
    assert "skip" in capsys.readouterr().out.lower()


def test_package_to_zip_one_zip_per_subfolder(tmp_path):
    """The contract is one <folder>.zip per immediate subfolder, sorted."""
    extract_dir = tmp_path / "03_extracted_files"
    out_zip_dir = tmp_path / "04_finished_zip"
    out_zip_dir.mkdir(parents=True)

    for name in ("zebra", "alpha"):
        course = extract_dir / name
        course.mkdir(parents=True)
        (course / MANIFEST).write_text(MANIFEST_CONTENT, encoding="utf-8")

    package_to_zip(extract_dir=extract_dir, fin_zip_dir=out_zip_dir)

    assert sorted(z.name for z in out_zip_dir.glob("*.zip")) == ["alpha_EDITED.zip", "zebra_EDITED.zip"]


# ---------------------------------------------------------------------------
# zip_to_imscc
# ---------------------------------------------------------------------------

def test_zip_to_imscc_creates_matching_imscc(extract_dir):
    extract_dir, out_zip_dir = extract_dir

    package_to_zip(extract_dir=extract_dir, fin_zip_dir=out_zip_dir)

    imscc_dir = extract_dir / "05_finished_imscc"
    imscc_dir.mkdir(parents=True)

    zip_to_imscc(fin_zip_dir=out_zip_dir, fin_imscc_dir=imscc_dir)

    imscc = imscc_dir / IMSCC_NAME
    finished_zip = out_zip_dir / ZIP_NAME

    assert imscc.is_file()

    # The .imscc is byte-for-byte identical to the .zip (it is just a rename)
    assert imscc.read_bytes() == finished_zip.read_bytes()

    # ...and it is still a valid zip with the same contents
    with zipfile.ZipFile(finished_zip) as zf_zip, zipfile.ZipFile(imscc) as zf_imscc:
        assert zf_zip.namelist() == zf_imscc.namelist()
        assert MANIFEST in zf_imscc.namelist()
        assert not any(n.startswith(f"{COURSE}/") for n in zf_imscc.namelist())


def test_zip_to_imscc_skips_existing(extract_dir, capsys):
    extract_dir, out_zip_dir = extract_dir

    package_to_zip(extract_dir=extract_dir, fin_zip_dir=out_zip_dir)

    imscc_dir = extract_dir / "05_finished_imscc"
    imscc_dir.mkdir(parents=True)

    target = imscc_dir / IMSCC_NAME
    sentinel = b"DO-NOT-OVERWRITE"
    target.write_bytes(sentinel)

    zip_to_imscc(fin_zip_dir=out_zip_dir, fin_imscc_dir=imscc_dir)

    assert target.read_bytes() == sentinel
    assert "skip" in capsys.readouterr().out.lower()