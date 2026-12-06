import argparse
import sys

from pathlib import Path

# Project specific imports
from .paths import ROOT
from csse.parsing import canvas_parser, imscc_tools


def main():
    # Parse the arguments and verify paths
    try:
        args_parser = canvas_parser.generate_arg_parser()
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
    imscc_tools.extract_from_imscc(
        raw_imscc_dir=args["raw_imscc_dir"],
        raw_zip_dir=args["raw_zip_dir"],
        dest_dir=args["extract_dir"]
    )


