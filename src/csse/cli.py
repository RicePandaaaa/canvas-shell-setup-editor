import argparse
import sys

from pathlib import Path

# Project specific imports
from .paths import ROOT
from .parsing.extract_raw_imscc import extract_all


def main():
    parser = argparse.ArgumentParser()

    # Although project has these directories already, there's a non-zero chance the user prefers their own directories
    parser.add_argument("--raw-imscc-dir", type=Path, default=ROOT / "01_raw_imscc")
    parser.add_argument("--raw-zip-dir",  type=Path, default=ROOT / "02_raw_zip")
    parser.add_argument("--extract-dir",   type=Path, default=ROOT / "03_extracted_files")
    parser.add_argument("--fin-zip-dir",   type=Path, default=ROOT / "04_finished_zip")
    parser.add_argument("--fin-imscc-dir", type=Path, default=ROOT / "05_finished_imscc")

    args: dict[str, Path] = vars(parser.parse_args())

    # Non existent folder error handling
    for arg, dir_path in args.items():
        if not dir_path.is_dir():
            # Reformat the argument name correctly
            arg_name = f"--{arg.replace('_', '-')}"
            sys.exit(f"Error: \"{dir_path}\", provided for {arg_name}, is not a valid directory.")