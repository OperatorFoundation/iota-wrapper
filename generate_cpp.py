"""
Generate CPP subcommand - Generate C++ implementation files from database
"""

from datetime import datetime
from collections import defaultdict
from database import DatabaseManager


def setup_generate_cpp_parser(subparsers):
    """Setup argument parser for generate cpp subcommand."""
    cpp_parser = subparsers.add_parser('cpp', help='Generate C++ implementation file')
    cpp_parser.add_argument('-c', '--class-name', required=True, help='Class name to generate')
    cpp_parser.add_argument('-o', '--output', help='Output file path (default: IotaClassName.cpp)')
    cpp_parser.add_argument('-t', '--types', help='Comma-separated list of allowed types')
    cpp_parser.add_argument('-g', '--group', action='store_true', help='Group functions by arity and return type')
    cpp_parser.add_argument('-d', '--database', default='cpp_functions.db',
                         help='SQLite database file (default: cpp_functions.db)')


def generate_cpp_command(args):
    """Handle the generate cpp subcommand."""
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

        # Collect function details and track overloads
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

        # Build function list with overload information
        function_list = []
        for func_name, versions in function_map.items():
            if len(versions) > 1:
                # Multiple arities - mark as overloaded list
                # Store all versions for generating the implementation
                function_list.append({
                    'func_name': func_name,
                    'return_type': versions[0]['return_type'],  # Assume same return type
                    'is_inline': versions[0]['is_inline'],
                    'args_list': [],  # Not used for overloaded functions
                    'arg_count': max(v['arg_count'] for v in versions),  # Max arity
                    'has_pointer': any(v['has_pointer'] for v in versions),
                    'is_overloaded': True,
                    'overload_versions': sorted(versions, key=lambda v: v['arg_count'])
                })
            else:
                versions[0]['is_overloaded'] = False
                function_list.append(versions[0])

        if not function_list:
            print("No functions match the specified filters")
            return

        # Generate output filename
        output_file = args.output or f"Iota{class_name}.cpp"

        # Generate cpp content
        content = _generate_cpp_content(class_name, function_list, args.group)

        # Write to file
        with open(output_file, 'w') as f:
            f.write(content)

        print(f"Generated {output_file} with {len(function_list)} function(s)")


def _generate_cpp_content(class_name, function_list, grouped):
    """Generate the cpp file content."""
    lines = []

    # Header comment
    lines.append("//")
    lines.append(f"// Generated by iota-wrapper on {datetime.now().strftime('%m/%d/%y')}")
    lines.append("//")
    lines.append("")

    # Include header
    lines.append(f'#include "Iota{class_name}.h"')
    lines.append("")
    lines.append("#include <storage/storage.h>")
    lines.append("#include <storage/word_array.h>")
    lines.append("#include <storage/word.h>")
    lines.append("")

    # Initialize method
    lines.append(f"void Iota{class_name}::initialize(EffectsProvider* effects_register)")
    lines.append("{")
    lines.append("}")
    lines.append("")

    # Function implementations
    if grouped:
        lines.extend(_format_grouped_implementations(class_name, function_list))
    else:
        lines.extend(_format_linear_implementations(class_name, function_list))

    # Static member initialization
    lines.append(f"{class_name}* Iota{class_name}::instance;")
    lines.append("")

    return '\n'.join(lines)


def _format_linear_implementations(class_name, function_list):
    """Format function implementations in linear style."""
    lines = []

    for func in function_list:
        lines.extend(_generate_function_impl(class_name, func))

    return lines


def _format_grouped_implementations(class_name, function_list):
    """Format function implementations grouped by arity and return type."""
    lines = []

    # Group functions
    groups = defaultdict(lambda: defaultdict(list))

    for func in function_list:
        # Check if it's an overloaded function (force to List)
        if func.get('is_overloaded', False):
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

        lines.append(f"// {arity}s")

        for ret_type in ret_order:
            if ret_type not in groups[arity]:
                continue

            funcs = groups[arity][ret_type]

            for func in funcs:
                lines.extend(_generate_function_impl(class_name, func))

    return lines


def _generate_function_impl(class_name, func):
    """Generate implementation for a single function."""
    lines = []

    # Check if this is an overloaded function
    if func.get('is_overloaded', False):
        return _generate_overloaded_function_impl(class_name, func)

    # Function signature
    signature = _transform_signature(class_name, func)
    lines.append(signature)
    lines.append("{")

    # Generate body based on arity and types
    arg_count = func['arg_count']
    return_type = func['return_type'].strip()
    returns_void = (return_type == 'void')
    returns_integer = _is_integer_type(return_type)

    if arg_count == 0:
        # Nilad - just call the original function
        if returns_integer:
            lines.append(f"  const {return_type} result = instance->{func['func_name']}();")
            lines.append("  const int converted = static_cast<int>(result);")
            lines.append("  return Word::make(converted, NounType::INTEGER);")
        else:
            lines.append(f"  instance->{func['func_name']}();")
            if returns_void:
                lines.append("  return WordArray::nil();")

    elif arg_count == 1:
        # Monad
        if func['args_list']:
            arg_type = func['args_list'][0][0].strip()

            if _is_integer_type(arg_type):
                # Integer argument monad
                lines.append("  if(std::holds_alternative<int>(i.i))")
                lines.append("  {")
                lines.append("    const int value = std::get<int>(i.i);")
                lines.append(f"    const {arg_type} converted = static_cast<{arg_type}>(value);")

                if returns_integer:
                    lines.append(f"    const {return_type} result = instance->{func['func_name']}(converted);")
                    lines.append("    const int result_int = static_cast<int>(result);")
                    lines.append("    return Word::make(result_int, NounType::INTEGER);")
                else:
                    lines.append(f"    instance->{func['func_name']}(converted);")
                    if returns_void:
                        lines.append("    return WordArray::nil();")

                lines.append("  }")
                lines.append("  else")
                lines.append("  {")
                lines.append("    return Word::make(UNSUPPORTED_OBJECT, NounType::ERROR);")
                lines.append("  }")
            else:
                # Non-integer monad - just return nil for now
                if returns_void:
                    lines.append("  return WordArray::nil();")
        else:
            # No args list - just return nil
            if returns_void:
                lines.append("  return WordArray::nil();")

    elif arg_count == 2:
        # Dyad
        if len(func['args_list']) >= 2:
            arg1_type = func['args_list'][0][0].strip()
            arg2_type = func['args_list'][1][0].strip()

            if _is_integer_type(arg1_type) and _is_integer_type(arg2_type):
                # Both arguments are integers
                lines.append("  if(std::holds_alternative<int>(i.i) && std::holds_alternative<int>(x.i))")
                lines.append("  {")
                lines.append("    const int value1 = std::get<int>(i.i);")
                lines.append("    const int value2 = std::get<int>(x.i);")
                lines.append(f"    const {arg1_type} converted1 = static_cast<{arg1_type}>(value1);")
                lines.append(f"    const {arg2_type} converted2 = static_cast<{arg2_type}>(value2);")

                if returns_integer:
                    lines.append(f"    const {return_type} result = instance->{func['func_name']}(converted1, converted2);")
                    lines.append("    const int result_int = static_cast<int>(result);")
                    lines.append("    return Word::make(result_int, NounType::INTEGER);")
                else:
                    lines.append(f"    instance->{func['func_name']}(converted1, converted2);")
                    if returns_void:
                        lines.append("    return WordArray::nil();")

                lines.append("  }")
                lines.append("  else")
                lines.append("  {")
                lines.append("    return Word::make(UNSUPPORTED_OBJECT, NounType::ERROR);")
                lines.append("  }")
            else:
                # Non-integer dyad - just return nil for now
                if returns_void:
                    lines.append("  return WordArray::nil();")
        else:
            # Not enough args - just return nil
            if returns_void:
                lines.append("  return WordArray::nil();")

    else:
        # List (3+ arguments)
        if func['args_list']:
            # Check if all arguments are integers
            all_integers = all(_is_integer_type(arg_type) for arg_type, _, _ in func['args_list'])

            if all_integers:
                # All arguments are integers - unwrap from vector
                lines.append("  if(std::holds_alternative<ints>(i.i))")
                lines.append("  {")
                lines.append("    const ints& values = std::get<ints>(i.i);")
                lines.append(f"    if(values.size() == {arg_count})")
                lines.append("    {")

                # Extract and convert each argument
                for idx, (arg_type, _, _) in enumerate(func['args_list']):
                    lines.append(f"      const {arg_type.strip()} arg{idx} = static_cast<{arg_type.strip()}>(values[{idx}]);")

                # Build argument list for function call
                arg_names = ", ".join([f"arg{idx}" for idx in range(arg_count)])

                if returns_integer:
                    lines.append(f"      const {return_type} result = instance->{func['func_name']}({arg_names});")
                    lines.append("      const int result_int = static_cast<int>(result);")
                    lines.append("      return Word::make(result_int, NounType::INTEGER);")
                else:
                    lines.append(f"      instance->{func['func_name']}({arg_names});")
                    if returns_void:
                        lines.append("      return WordArray::nil();")

                lines.append("    }")
                lines.append("    else")
                lines.append("    {")
                lines.append("      return Word::make(UNSUPPORTED_OBJECT, NounType::ERROR);")
                lines.append("    }")
                lines.append("  }")
                lines.append("  else")
                lines.append("  {")
                lines.append("    return Word::make(UNSUPPORTED_OBJECT, NounType::ERROR);")
                lines.append("  }")
            else:
                # Not all integers - empty body for now
                if returns_void:
                    lines.append("  return WordArray::nil();")
        else:
            # No args list - just return nil
            if returns_void:
                lines.append("  return WordArray::nil();")

    lines.append("}")
    lines.append("")

    return lines


def _generate_overloaded_function_impl(class_name, func):
    """Generate implementation for an overloaded function with multiple arities."""
    lines = []

    func_name = func['func_name']
    return_type = func['return_type'].strip()
    returns_void = (return_type == 'void')
    returns_integer = _is_integer_type(return_type)

    # Function signature - always takes Storage& i
    lines.append(f"Storage Iota{class_name}::{func_name}(const Storage& i)")
    lines.append("{")

    # Check if input is an integer vector
    lines.append("  if(std::holds_alternative<ints>(i.i))")
    lines.append("  {")
    lines.append("    const ints& values = std::get<ints>(i.i);")
    lines.append("")

    # Generate a case for each overload, ordered by arity
    for idx, version in enumerate(func['overload_versions']):
        arg_count = version['arg_count']
        args_list = version['args_list']

        # Check if all arguments are integers
        all_integers = all(_is_integer_type(arg_type) for arg_type, _, _ in args_list)

        if not all_integers:
            continue  # Skip non-integer overloads for now

        # Generate the size check
        if idx == 0:
            lines.append(f"    if(values.size() == {arg_count})")
        else:
            lines.append(f"    else if(values.size() == {arg_count})")
        lines.append("    {")

        # Extract and convert each argument
        for arg_idx, (arg_type, _, _) in enumerate(args_list):
            lines.append(f"      const {arg_type.strip()} arg{arg_idx} = static_cast<{arg_type.strip()}>(values[{arg_idx}]);")

        # Build argument list for function call
        arg_names = ", ".join([f"arg{arg_idx}" for arg_idx in range(arg_count)])

        # Call the function
        if returns_integer:
            lines.append(f"      const {return_type} result = instance->{func_name}({arg_names});")
            lines.append("      const int result_int = static_cast<int>(result);")
            lines.append("      return Word::make(result_int, NounType::INTEGER);")
        else:
            lines.append(f"      instance->{func_name}({arg_names});")
            if returns_void:
                lines.append("      return WordArray::nil();")

        lines.append("    }")

    # Default case - wrong number of arguments
    lines.append("    else")
    lines.append("    {")
    lines.append("      return Word::make(UNSUPPORTED_OBJECT, NounType::ERROR);")
    lines.append("    }")

    lines.append("  }")
    lines.append("  else")
    lines.append("  {")
    lines.append("    return Word::make(UNSUPPORTED_OBJECT, NounType::ERROR);")
    lines.append("  }")

    lines.append("}")
    lines.append("")

    return lines


def _transform_signature(class_name, func):
    """Transform function signature based on arity."""
    arg_count = func['arg_count']
    func_name = func['func_name']

    if arg_count == 0:
        return f"Storage Iota{class_name}::{func_name}()"
    elif arg_count == 1:
        return f"Storage Iota{class_name}::{func_name}(const Storage& i)"
    elif arg_count == 2:
        return f"Storage Iota{class_name}::{func_name}(const Storage& i, const Storage& x)"
    else:
        return f"Storage Iota{class_name}::{func_name}(const Storage& i)"


def _is_integer_type(type_str):
    """Check if a type string represents an integer type (including bool)."""
    type_lower = type_str.lower().replace('const', '').replace('&', '').strip()
    int_types = ['int', 'uint', 'int8', 'uint8', 'int16', 'uint16', 'int32', 'uint32',
                 'int64', 'uint64', 'long', 'short', 'bool', 'size_t', 'int8_t', 'uint8_t',
                 'int16_t', 'uint16_t', 'int32_t', 'uint32_t', 'int64_t', 'uint64_t']

    return any(int_type in type_lower for int_type in int_types)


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
