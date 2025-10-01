#!/usr/bin/env python3
"""
C++ Header Parser and Function Extractor - Main Entry Point
"""

import argparse
import sys

# Import subcommands
from extract import extract_command, setup_extract_parser
from list_functions import list_command, setup_list_parser
from list_types import types_command, setup_types_parser
from generate import generate_command, setup_generate_parser

def main():
  """Main entry point for the script."""
  parser = argparse.ArgumentParser(
    description='C++ Header Parser - Extract class information from header files'
  )

  subparsers = parser.add_subparsers(dest='command', help='Available commands')

  # Setup subcommand parsers
  setup_extract_parser(subparsers)
  setup_list_parser(subparsers)
  setup_types_parser(subparsers)
  setup_generate_parser(subparsers)

  args = parser.parse_args()

  if not args.command:
    parser.print_help()
    sys.exit(1)

  # Route to appropriate command
  if args.command == 'extract':
    extract_command(args)
  elif args.command == 'list':
    list_command(args)
  elif args.command == 'types':
    types_command(args)
  elif args.command == 'generate':
    generate_command(args)
  elif args.command == 'generate':
    generate_command(args)

if __name__ == '__main__':
  main()
