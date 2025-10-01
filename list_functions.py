"""
List subcommand - List functions from database
"""

from collections import defaultdict
from database import DatabaseManager

def setup_list_parser(subparsers):
  """Setup argument parser for list subcommand."""
  list_parser = subparsers.add_parser('list', help='List functions from the database')
  list_parser.add_argument('-c', '--class-name', help='Filter by class name')
  list_parser.add_argument('-t', '--types',
                           help='Comma-separated list of allowed types (filters functions to only show those using these types)')
  list_parser.add_argument('-g', '--group', action='store_true', help='Group functions by arity and return type')
  list_parser.add_argument('-d', '--database', default='cpp_functions.db',
                           help='SQLite database file (default: cpp_functions.db)')

def list_command(args):
  """Handle the list subcommand."""
  with DatabaseManager(args.database) as db:
    cursor = db.conn.cursor()

    # Parse allowed types if provided
    allowed_types = None
    if args.types:
      allowed_types = set(t.strip() for t in args.types.split(','))

    # Build query based on filters
    query = """
            SELECT c.name, f.name, f.return_type, f.is_inline, f.id
            FROM functions f
                     JOIN classes c ON f.class_id = c.id \
            """
    params = []

    if args.class_name:
      query += " WHERE c.name = ?"
      params.append(args.class_name)

    query += " ORDER BY c.name, f.name"

    cursor.execute(query, params)
    functions = cursor.fetchall()

    if not functions:
      print("No functions found in database")
      return

    # Collect functions with their details
    function_list = []

    for class_name, func_name, return_type, is_inline, func_id in functions:
      # Get arguments for this function
      cursor.execute("""
                     SELECT arg_type, arg_name, default_value
                     FROM arguments
                     WHERE function_id = ?
                     ORDER BY position
                     """, (func_id,))
      args_list = cursor.fetchall()

      # Check type filter if enabled
      if allowed_types is not None:
        # Check return type
        if return_type.strip() not in allowed_types:
          continue

        # Check all argument types
        all_args_match = True
        for arg_type, _, _ in args_list:
          if arg_type.strip() not in allowed_types:
            all_args_match = False
            break

        if not all_args_match:
          continue

      # Format arguments
      arg_strings = []
      has_pointer_args = False
      for arg_type, arg_name, default_val in args_list:
        if '*' in arg_type:
          has_pointer_args = True
        arg_str = arg_type
        if arg_name:
          arg_str += f" {arg_name}"
        if default_val:
          arg_str += f" = {default_val}"
        arg_strings.append(arg_str)

      args_formatted = ", ".join(arg_strings) if arg_strings else ""
      inline_marker = "inline " if is_inline else ""

      function_list.append({
        'class_name': class_name,
        'func_name': func_name,
        'return_type': return_type,
        'inline_marker': inline_marker,
        'args_formatted': args_formatted,
        'arg_count': len(args_list),
        'has_pointer_args': has_pointer_args
      })

    if not function_list:
      print("No functions found matching criteria")
      return

    if args.group:
      _display_grouped(function_list)
    else:
      _display_linear(function_list)

def _classify_return_type(return_type):
  """Classify return type into Nil, INT, CHAR, SPECIAL, or MIXED."""
  rt = return_type.strip().lower()

  # Check for pointers first
  if '*' in rt:
    return 'SPECIAL'

  if rt == 'void':
    return 'Nil'

  # Check for integer types (including const variants)
  int_types = ['int', 'uint', 'int8', 'uint8', 'int16', 'uint16', 'int32', 'uint32',
               'int64', 'uint64', 'long', 'short', 'bool', 'size_t']

  for int_type in int_types:
    if int_type in rt:
      return 'INT'

  # Check for char types (not char*)
  if 'char' in rt:
    return 'CHAR'

  return 'MIXED'

def _classify_arity(arg_count):
  """Classify function by number of arguments."""
  if arg_count == 0:
    return 'Nilad'
  elif arg_count == 1:
    return 'Monad'
  elif arg_count == 2:
    return 'Dyad'
  else:
    return 'List'

def _display_linear(function_list):
  """Display functions in linear format."""
  for func in function_list:
    print(f"{func['class_name']}::{func['inline_marker']}{func['return_type']} "
          f"{func['func_name']}({func['args_formatted']})")

  print(f"\nTotal: {len(function_list)} function(s)")

def _display_grouped(function_list):
  """Display functions grouped by arity and return type."""
  # Group functions
  groups = defaultdict(lambda: defaultdict(list))

  for func in function_list:
    arity = _classify_arity(func['arg_count'])

    # Check if function has pointer return or pointer arguments
    has_pointer = '*' in func['return_type'] or func['has_pointer_args']

    if has_pointer:
      ret_type = 'SPECIAL'
    else:
      ret_type = _classify_return_type(func['return_type'])

    groups[arity][ret_type].append(func)

  # Define order for display
  arity_order = ['Nilad', 'Monad', 'Dyad', 'List']
  ret_order = ['Nil', 'INT', 'CHAR', 'MIXED', 'SPECIAL']

  total_count = 0

  for arity in arity_order:
    if arity not in groups:
      continue

    print(f"\n{'=' * 70}")
    print(f"  {arity.upper()} (takes {_arity_description(arity)})")
    print(f"{'=' * 70}")

    for ret_type in ret_order:
      if ret_type not in groups[arity]:
        continue

      funcs = groups[arity][ret_type]
      print(f"\n  --- {ret_type} ({_return_description(ret_type)}) ---")

      for func in funcs:
        print(f"    {func['class_name']}::{func['inline_marker']}{func['return_type']} "
              f"{func['func_name']}({func['args_formatted']})")
        total_count += 1

  print(f"\n{'=' * 70}")
  print(f"Total: {total_count} function(s)")

def _arity_description(arity):
  """Get human-readable description of arity."""
  descriptions = {
    'Nilad': 'no arguments',
    'Monad': 'one argument',
    'Dyad': 'two arguments',
    'List': 'more than two arguments'
  }
  return descriptions.get(arity, '')

def _return_description(ret_type):
  """Get human-readable description of return type category."""
  descriptions = {
    'Nil': 'returns void',
    'INT': 'returns integer or bool',
    'CHAR': 'returns char',
    'MIXED': 'returns other types',
    'SPECIAL': 'uses pointers'
  }
  return descriptions.get(ret_type, '')
