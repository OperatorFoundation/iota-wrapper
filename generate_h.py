"""
Generate H subcommand - Generate C++ header files from database
"""

from datetime import datetime
from collections import defaultdict
from database import DatabaseManager


def setup_generate_h_parser(subparsers):
    """Setup argument parser for generate h subcommand."""
    h_parser = subparsers.add_parser('h', help='Generate C++ header file')
    h_parser.add_argument('-c', '--class-name', required=True, help='Class name to generate')
    h_parser.add_argument('-o', '--output', help='Output file path (default: IotaClassName.h)')
    h_parser.add_argument('-t', '--types', help='Comma-separated list of allowed types')
    h_parser.add_argument('-g', '--group', action='store_true', help='Group functions by arity and return type')
    h_parser.add_argument('-d', '--database', default='cpp_functions.db',
                         help='SQLite database file (default: cpp_functions.db)')


def generate_h_command(args):
    """Handle the generate h subcommand."""
    with DatabaseManager(args.database) as db:
        cursor = db.conn.cursor()

        # Get class info
        cursor.execute("SELECT name, header_file FROM classes WHERE name = ?", (args.class_name,))
        result = cursor.fetchone()

        if not result:
            print(f"Error: Class '{args.class_name}' not found in database")
            return

        class_name, original_header = result

        # Parse allowed types if provided
        allowed_types = None
        if args.types:
            allowed_types = set(t.strip() for t in args.types.split(','))

        # Get functions
        query = """
            SELECT f.name, f.return_type, f.is_inline, f.id
            FROM functions f
            WHERE f.class_id = (SELECT id FROM classes WHERE name = ?)
            ORDER BY f.name
        """

        cursor.execute(query, (args.class_name,))
        functions = cursor.fetchall()

        if not functions:
            print(f"No functions found for class '{args.class_name}'")
            return

        # Collect function details and track duplicates
        function_map = {}  # name -> list of function details

        for func_name, return_type, is_inline, func_id in functions:
            cursor.execute("""
                SELECT arg_type, arg_name, default_value
                FROM arguments
                WHERE function_id = ?
                ORDER BY position
            """, (func_id,))
            args_list = cursor.fetchall()

            # Check type filter
            if allowed_types is not None:
                if return_type.strip() not in allowed_types:
                    continue

                all_args_match = True
                for arg_type, _, _ in args_list:
                    if arg_type.strip() not in allowed_types:
                        all_args_match = False
                        break

                if not all_args_match:
                    continue

            # Check for pointers
            has_pointer_args = any('*' in arg_type for arg_type, _, _ in args_list)
            has_pointer = '*' in return_type or has_pointer_args

            func_info = {
                'func_name': func_name,
                'return_type': return_type,
                'is_inline': is_inline,
                'args_list': args_list,
                'arg_count': len(args_list),
                'has_pointer': has_pointer
            }

            if func_name not in function_map:
                function_map[func_name] = []
            function_map[func_name].append(func_info)

        # Deduplicate: if a function name has multiple arities, treat as LIST
        function_list = []
        for func_name, versions in function_map.items():
            if len(versions) > 1:
                # Multiple arities - always treat as overloaded list
                # Use the version with most arguments for metadata, but mark as force_list
                max_version = max(versions, key=lambda v: v['arg_count'])
                max_version['force_list'] = True
                max_version['is_overloaded'] = True
                function_list.append(max_version)
            else:
                versions[0]['force_list'] = False
                versions[0]['is_overloaded'] = False
                function_list.append(versions[0])

        if not function_list:
            print("No functions match the specified filters")
            return

        # Generate output filename
        output_file = args.output or f"Iota{class_name}.h"

        # Generate header content
        content = _generate_header_content(class_name, original_header, function_list, args.group)

        # Write to file
        with open(output_file, 'w') as f:
            f.write(content)

        print(f"Generated {output_file} with {len(function_list)} function(s)")


def _generate_header_content(class_name, original_header, function_list, grouped):
    """Generate the header file content."""
    lines = []

    # Header comment
    lines.append("//")
    lines.append(f"// Generated by iota-wrapper on {datetime.now().strftime('%m/%d/%y')}")
    lines.append("//")
    lines.append("")

    # Include guards
    guard_name = f"IOTA_{class_name.upper()}_H"
    lines.append(f"#ifndef {guard_name}")
    lines.append(f"#define {guard_name}")
    lines.append("")

    # Add includes
    lines.append("#include <storage/storage.h>")
    lines.append("#include <effects/effects_provider.h>")
    # Extract just the filename from the original header path
    header_filename = original_header.split('/')[-1] if original_header else f"{class_name}.h"
    lines.append(f"#include <{header_filename}>")
    lines.append("")

    # Class declaration
    lines.append(f"class Iota{class_name}")
    lines.append("{")
    lines.append("  public:")
    lines.append("    static void initialize(EffectsProvider* effects_register);")
    lines.append("")

    if grouped:
        lines.extend(_format_grouped_functions(function_list))
    else:
        lines.extend(_format_linear_functions(function_list))

    # Private section
    lines.append("")
    lines.append("  private:")
    lines.append(f"    static {class_name}* instance;")

    lines.append("};")
    lines.append("")
    lines.append(f"#endif //{guard_name}")
    lines.append("")

    return '\n'.join(lines)


def _format_linear_functions(function_list):
    """Format functions in linear style."""
    lines = []

    for func in function_list:
        # Transform signature based on arity
        signature = _transform_signature(func)
        lines.append(f"    static {signature};")

    return lines


def _format_grouped_functions(function_list):
    """Format functions grouped by arity and return type."""
    lines = []

    # Group functions
    groups = defaultdict(lambda: defaultdict(list))

    for func in function_list:
        # Check if forced to LIST first
        if func.get('force_list', False):
            arity = 'List'
        else:
            arity = _classify_arity(func['arg_count'])

        if func['has_pointer']:
            ret_type = 'SPECIAL'
        else:
            ret_type = _classify_return_type(func['return_type'])

        groups[arity][ret_type].append(func)

    # Define display order
    arity_order = ['Nilad', 'Monad', 'Dyad', 'List']
    ret_order = ['Nil', 'INT', 'CHAR', 'MIXED', 'SPECIAL']

    first_section = True

    for arity in arity_order:
        if arity not in groups:
            continue

        if not first_section:
            lines.append("")
        first_section = False

        lines.append(f"    // {arity}s")

        for ret_type in ret_order:
            if ret_type not in groups[arity]:
                continue

            funcs = groups[arity][ret_type]

            for func in funcs:
                # Transform signature based on arity
                signature = _transform_signature(func)
                lines.append(f"    static {signature};")

    return lines


def _transform_signature(func):
    """Transform function signature based on arity."""
    arg_count = func['arg_count']
    func_name = func['func_name']

    if arg_count == 0:
        # Nilad - no arguments, return Storage
        return f"Storage {func_name}()"
    elif arg_count == 1:
        # Monad - one Storage argument called 'i', return Storage
        return f"Storage {func_name}(const Storage& i)"
    elif arg_count == 2:
        # Dyad - two Storage arguments called 'i' and 'x', return Storage
        return f"Storage {func_name}(const Storage& i, const Storage& x)"
    else:
        # List - treat same as Monad
        return f"Storage {func_name}(const Storage& i)"


def _classify_return_type(return_type):
    """Classify return type."""
    rt = return_type.strip().lower()

    if '*' in rt:
        return 'SPECIAL'

    if rt == 'void':
        return 'Nil'

    int_types = ['int', 'uint', 'int8', 'uint8', 'int16', 'uint16', 'int32', 'uint32',
                 'int64', 'uint64', 'long', 'short', 'bool', 'size_t']

    for int_type in int_types:
        if int_type in rt:
            return 'INT'

    if 'char' in rt:
        return 'CHAR'

    return 'MIXED'


def _classify_arity(arg_count):
    """Classify function by arity."""
    if arg_count == 0:
        return 'Nilad'
    elif arg_count == 1:
        return 'Monad'
    elif arg_count == 2:
        return 'Dyad'
    else:
        return 'List'
