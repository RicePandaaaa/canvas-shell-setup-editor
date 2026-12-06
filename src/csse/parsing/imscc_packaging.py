# For directory pathing
from pathlib import Path

# For dealing with the imscc and zip files
import shutil
import zipfile
import csv

# Project specific imports
from ..paths import ROOT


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

    # Extract each imscc file one by one
    for imscc_file in raw_imscc_dir.glob("*.imscc"):
        imscc_file_path = raw_imscc_dir / imscc_file
        zip_file_path = raw_zip_dir / f"{imscc_file.stem}.zip"

        if zip_file_path.exists():
            print(f"Skipping \"{imscc_file.name}\" as its zip copy already exists in {raw_zip_dir}")
            continue
        
        # First create the ZIP file (in case user wants to keep as copy or for viewing)
        # .imscc and .zip are the same in practice, but follow "give too much, not too little" personal philosophy
        shutil.copy(src=imscc_file_path, dst=zip_file_path)

    # Extract each zip file one by one
    for zip_file in raw_zip_dir.glob("*.zip"):
        extracted_folder_path = dest_dir / zip_file.stem

        with zipfile.ZipFile(zip_file) as z:
            z.extractall(extracted_folder_path)
