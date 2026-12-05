import shutil
import zipfile
from pathlib import Path

# Project specific imports
from csse.paths import ROOT


def extract_all(raw_imscc_dir: Path, raw_zip_dir: Path, dest_dir: Path) -> None:
    """
    Extracts all the files from each .imscc file in the given directory

    Args:
        raw_imscc_dir (Path): Path to directory with the raw .imscc files
        raw_zip_dir (Path):   Path to directory to store the converted raw zip folders
        dest_dir (Path):      Path to directory to store the fully extracted data folders

    Returns:
        None
    """

    pass