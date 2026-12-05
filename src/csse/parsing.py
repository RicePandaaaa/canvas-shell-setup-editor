# For argument parser and path verification
from ast import arg
import argparse
from pathlib import Path

# For dealing with the imscc and zip files
import shutil
import zipfile

# Project specific imports
from .paths import ROOT


def extract_from_imscc(raw_imscc_dir: Path, raw_zip_dir: Path, dest_dir: Path) -> None:
    """
    Extracts all the files from each .imscc file in the given directory

    Args:
        raw_imscc_dir (Path): Path to directory with the raw .imscc files
        raw_zip_dir (Path):   Path to directory to store the converted raw zip folders
        dest_dir (Path):      Path to directory to store the fully extracted data folders

    Returns:
        None
    """

    # Copy the .imscc into a zip
    pass


def generate_arg_parser() -> argparse.ArgumentParser:
    """
    Generates the argument parser for this project

    Returns:
        An argument parser with an argument for each required path (with default paths)
    """
    args_parser = argparse.ArgumentParser()

    # Although project has these directories already, there's a non-zero chance the user prefers their own directories
    args_parser.add_argument("--raw-imscc-dir", type=_verified_Path, default=ROOT / "pipeline" / "01_raw_imscc")
    args_parser.add_argument("--raw-zip-dir",   type=_verified_Path, default=ROOT / "pipeline" / "02_raw_zip")
    args_parser.add_argument("--extract-dir",   type=_verified_Path, default=ROOT / "pipeline" / "03_extracted_files")
    args_parser.add_argument("--fin-zip-dir",   type=_verified_Path, default=ROOT / "pipeline" / "04_finished_zip")
    args_parser.add_argument("--fin-imscc-dir", type=_verified_Path, default=ROOT / "pipeline" / "05_finished_imscc")

    return args_parser


def _verified_Path(path_str: str) -> Path:
    """
    Returns the Path from a given string, if valid

    Args:
        path_str (str): String to check if can be converted into valid Path

    Returns:
        The Path object containing a valid directory path based from path_str

    Raises:
        NotADirectoryError: If Path(path_str) is not a valid directory
    """
    potential_path = Path(path_str)

    if not potential_path.is_dir():
        raise NotADirectoryError(f"\"{potential_path}\" is not a valid directory.")
    
    return potential_path