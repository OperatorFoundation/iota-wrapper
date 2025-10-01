"""
Extract subcommand - Extract functions from C++ headers
"""

from database import DatabaseManager
from parser import CppHeaderParser

def setup_extract_parser(subparsers):
  """Setup argument parser for extract subcommand."""
  extract_parser = subparsers.add_parser('extract', help='Extract functions from a C++ class')
  extract_parser.add_argument('class_name', help='Name of the C++ class to extract')
  extract_parser.add_argument('header_file', help='Path to the header (.h) file')
  extract_parser.add_argument('-d', '--database', default='cpp_functions.db',
                              help='SQLite database file (default: cpp_functions.db)')

def extract_command(args):
  """Handle the extract subcommand."""
  parser = CppHeaderParser(args.header_file)

  with DatabaseManager(args.database) as db:
    class_id = db.add_class(args.class_name, str(args.header_file))

    functions = parser.extract_public_functions(args.class_name)

    if not functions:
      print(f"No public functions found for class '{args.class_name}'")
      return

    for return_type, func_name, arguments, is_inline in functions:
      db.add_function(class_id, func_name, return_type, arguments, is_inline)

    print(f"Extracted {len(functions)} public function(s) from class '{args.class_name}'")
    print(f"Data saved to database: {args.database}")
