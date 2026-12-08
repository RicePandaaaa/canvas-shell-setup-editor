import argparse
import sys

from pathlib import Path

# Project specific imports
from .paths import ROOT
from csse.parsing import imscc_parser, imscc_packaging, xml_parser
from csse.course_data import course


def main():
    # Parse the arguments and verify paths
    try:
        args_parser = imscc_parser.generate_arg_parser()
    except NotADirectoryError as e:
        sys.exit(f"CLI Error: {e}")

    # Have the paths ready via a dict
    args: dict[str, Path] = vars(args_parser.parse_args())
    
    # Have the actual keys on hand for reference
    arg_keys = ['raw_imscc_dir',   # --raw-imscc-dir
                           'raw_zip_dir',     # --raw-zip-dir
                           'extract_dir',     # --extract-dir
                           'fin_zip_dir',     # --fin-zip-dir
                           'fin_imscc_dir']   # --fin-imscc-dir

    # As the parser is parsing.py, this error alerts if this file or parsing.py
    # has updated argument names not reflected in the other file
    assert sorted(arg_keys) == sorted(list(args.keys())), "CODE ERROR: Mismatch in expected argument names"

    # Extract the .imscc files
    imscc_packaging.extract_from_imscc(
        raw_imscc_dir=args["raw_imscc_dir"],
        raw_zip_dir=  args["raw_zip_dir"],
        dest_dir=     args["extract_dir"]
    )

    # Parse the extracted folders and store them
    courses: list[course.Course] = []

    # Courses will be displayed to the user, so also sort them as glob() does not preserve order
    for folder_path in sorted(args["extract_dir"].glob("*/")):
        extracted_course = xml_parser.parse_course(folder_path)
        courses.append(extracted_course)

    # Re-package the extracted folders back into zips
    imscc_packaging.package_to_zip(
        extract_dir=args["extract_dir"],
        fin_zip_dir=args["fin_zip_dir"]
    )

    # Convert the finished zips into .imscc files
    imscc_packaging.zip_to_imscc(
        fin_zip_dir=  args["fin_zip_dir"],
        fin_imscc_dir=args["fin_imscc_dir"]
    )
