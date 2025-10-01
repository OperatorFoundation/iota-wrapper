"""
Types subcommand - List all types used in functions
"""

from database import DatabaseManager

def setup_types_parser(subparsers):
  """Setup argument parser for types subcommand."""
  types_parser = subparsers.add_parser('types', help='List all types used in functions')
  types_parser.add_argument('-c', '--class-name', help='Filter by class name')
  types_parser.add_argument('-d', '--database', default='cpp_functions.db',
                            help='SQLite database file (default: cpp_functions.db)')

def types_command(args):
  """Handle the types subcommand."""
  with DatabaseManager(args.database) as db:
    cursor = db.conn.cursor()

    # Collect all unique types
    types_set = set()

    # Get return types
    query = "SELECT DISTINCT return_type FROM functions"
    params = []

    if args.class_name:
      query += " WHERE class_id = (SELECT id FROM classes WHERE name = ?)"
      params.append(args.class_name)

    cursor.execute(query, params)
    for (return_type,) in cursor.fetchall():
      types_set.add(return_type.strip())

    # Get argument types
    query = "SELECT DISTINCT arg_type FROM arguments"

    if args.class_name:
      query += """ WHERE function_id IN 
                (SELECT id FROM functions WHERE class_id = 
                    (SELECT id FROM classes WHERE name = ?))
            """
      params = [args.class_name]
    else:
      params = []

    cursor.execute(query, params)
    for (arg_type,) in cursor.fetchall():
      types_set.add(arg_type.strip())

    if not types_set:
      print("No types found in database")
      return

    # Sort and display
    sorted_types = sorted(types_set)
    for type_name in sorted_types:
      print(type_name)

    print(f"\nTotal: {len(sorted_types)} unique type(s)")
