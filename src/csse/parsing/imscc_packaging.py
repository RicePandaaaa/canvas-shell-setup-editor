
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

    # Terminal output separatior: .imscc -> .zip
    print("--------------------------------------------#\n" \
          "Extraction step one: raw .imscc -> raw .zip #\n" \
          "--------------------------------------------#")

    # Extract each imscc file one by one
    for imscc_file in sorted(raw_imscc_dir.glob("*.imscc")):
        imscc_file_path = raw_imscc_dir / imscc_file
        zip_file_path = raw_zip_dir / f"{imscc_file.stem}.zip"

        if zip_file_path.exists():
            print(_terminal_output_message(was_successful=False, object_name=imscc_file.name, object_dest_path=raw_zip_dir))
            continue
        
        # First create the ZIP file (in case user wants to keep as copy or for viewing)
        # .imscc and .zip are the same in practice, but follow "give too much, not too little" personal philosophy
        shutil.copy(src=imscc_file_path, dst=zip_file_path)
        print(_terminal_output_message(was_successful=True, object_name=imscc_file.name, object_dest_path=raw_zip_dir))

    # Terminal output separatior: .zip -> extracted folder
    print("\n--------------------------------------------------#\n" \
          "Extraction step two: raw .zip -> extracted folder #\n" \
          "--------------------------------------------------#")

    # Extract each zip file one by one
    for zip_file in raw_zip_dir.glob("*.zip"):
        extracted_folder_path = dest_dir / zip_file.stem

        if extracted_folder_path.exists():
            print(_terminal_output_message(was_successful=False, object_name=zip_file.name, object_dest_path=dest_dir))
            continue

        with zipfile.ZipFile(zip_file) as z:
            z.extractall(extracted_folder_path)
            print(_terminal_output_message(was_successful=True, object_name=zip_file.name, object_dest_path=dest_dir))


def package_to_zip(extract_dir: Path, fin_zip_dir: Path) -> None:
    """Re-zip each extracted course folder's *contents* into a .zip in fin_zip_dir.

    Args:
        extract_dir (Path): Path to directory holding the extracted folders
        fin_zip_dir (Path): Path to directory to store the newly zipped folders
    """

    # Terminal output separatior: extracted folder -> .zip
    print("\n---------------------------------------------#\n" \
          "Packaging step one: extracted folder -> .zip #\n" \
          "---------------------------------------------#")

    # Re-zip each extracted course folder one by one (sorted for determinism)
    for folder_path in sorted(extract_dir.glob("*/")):
        zip_file_path = fin_zip_dir / f"{folder_path.name}_EDITED.zip"

        if zip_file_path.exists():
            print(_terminal_output_message(was_successful=False, object_name=folder_path.name, object_dest_path=fin_zip_dir))
            continue

        # Collect every file under the folder, sorted for a stable, deterministic order
        file_paths = sorted(
            file_path
            for file_path in folder_path.rglob("*")
            if file_path.is_file()
        )

        # Must zip at file level (not the folder itself)
        with zipfile.ZipFile(zip_file_path, "w", zipfile.ZIP_DEFLATED) as z:
            for file_path in file_paths:
                z.write(file_path, arcname=file_path.relative_to(folder_path))

        print(_terminal_output_message(was_successful=True, object_name=folder_path.name, object_dest_path=fin_zip_dir))


def zip_to_imscc(fin_zip_dir: Path, fin_imscc_dir: Path) -> None:
    """Copy each finished .zip in fin_zip_dir to fin_imscc_dir as a .imscc.

    Args:
        fin_zip_dir (Path):   Path to directory with finalized zip files
        fin_imscc_dir (Path): Path to directory with finalized imscc files
    """

    # Terminal output separatior: .zip -> .imscc
    print("\n-----------------------------------#\n" \
          "Packaging step two: .zip -> .imscc #\n" \
          "-----------------------------------#")

    # Convert each finished zip into an .imscc one by one
    for zip_file in sorted(fin_zip_dir.glob("*.zip")):
        imscc_file_path = fin_imscc_dir / f"{zip_file.stem}.imscc"

        if imscc_file_path.exists():
            print(_terminal_output_message(was_successful=False, object_name=zip_file.name, object_dest_path=fin_imscc_dir))
            continue

        # Canvas expects a .imscc, which is the same as zip in practice, so just a rename does the job
        shutil.copy(src=zip_file, dst=imscc_file_path)
        print(_terminal_output_message(was_successful=True, object_name=zip_file.name, object_dest_path=fin_imscc_dir))


def _terminal_output_message(was_successful: bool, object_name: str, object_dest_path: Path) -> str:
    """
    Outputs the "SKIPPED" or "SUCCESS" message for an object (file or folder) that was supposed to be extracted/packaged

    Arguments:
        was_successful (bool):   Whether or not the operation was successful (i.e. not skipped)
        object_name (str):       Literal name (.name) of the object (file/folder)
        object_dest_path (Path): Path of where the result of the extraction/packaging would be placed in (i.e. Path of parent folder)
    """

    if was_successful:
        return f"SUCCESS: {object_name} was created in {object_dest_path}"
    else:
        return f"SKIPPED: {object_name} was already created and was found in {object_dest_path}"
