"""
C++ Header file parsing
"""

import re
import sys
from pathlib import Path
from typing import List, Tuple, Optional


class CppHeaderParser:
    """Parses C++ header files to extract class information."""

    def __init__(self, header_path: str):
        self.header_path = Path(header_path)
        self.content = self._read_file()

    def _read_file(self) -> str:
        """Read the header file content."""
        try:
            with open(self.header_path, 'r', encoding='utf-8') as f:
                return f.read()
        except FileNotFoundError:
            print(f"Error: File '{self.header_path}' not found.")
            sys.exit(1)
        except Exception as e:
            print(f"Error reading file: {e}")
            sys.exit(1)

    def _remove_comments(self, text: str) -> str:
        """Remove C++ comments from text."""
        text = re.sub(r'//.*?$', '', text, flags=re.MULTILINE)
        text = re.sub(r'/\*.*?\*/', '', text, flags=re.DOTALL)
        return text

    def extract_class_body(self, class_name: str) -> Optional[str]:
        """Extract the entire class body between { and };"""
        content = self._remove_comments(self.content)

        # Find class declaration
        class_pattern = rf'\bclass\s+{re.escape(class_name)}\s*(?::\s*[^{{]*?)?\s*\{{'
        match = re.search(class_pattern, content)

        if not match:
            return None

        # Find matching closing brace
        start = match.end() - 1  # Position of opening {
        brace_count = 1
        i = start + 1

        while i < len(content) and brace_count > 0:
            if content[i] == '{':
                brace_count += 1
            elif content[i] == '}':
                brace_count -= 1
            i += 1

        if brace_count == 0:
            return content[start+1:i-1]

        return None

    def extract_public_sections(self, class_body: str) -> str:
        """Extract all public sections from class body."""
        # Split on access specifiers
        parts = re.split(r'\b(public|private|protected)\s*:', class_body)

        public_content = []
        i = 0
        while i < len(parts):
            if parts[i].strip() == 'public' and i + 1 < len(parts):
                # Get the content after 'public:'
                content = parts[i + 1]
                # Stop at next access specifier
                next_spec = re.search(r'\b(private|protected)\s*:', content)
                if next_spec:
                    content = content[:next_spec.start()]
                public_content.append(content)
            i += 1

        return '\n'.join(public_content)

    def parse_arguments(self, args_str: str) -> List[Tuple[str, Optional[str], Optional[str]]]:
        """Parse function arguments."""
        if not args_str or args_str.strip() == 'void':
            return []

        arguments = []
        args = self._split_args(args_str)

        for arg in args:
            arg = arg.strip()
            if not arg:
                continue

            # Split on = for default values
            default_val = None
            if '=' in arg:
                arg, default_val = arg.split('=', 1)
                arg = arg.strip()
                default_val = default_val.strip()

            # Use regex to properly split type and name
            # Handles: "int x", "int* x", "int *x", "int * x", "const int* x", etc.
            match = re.match(r'^(.+?)\s*([*&]*)\s*(\w+)$', arg)

            if match:
                base_type = match.group(1).strip()
                pointer_ref = match.group(2)
                arg_name = match.group(3)

                # Combine base type with pointer/reference
                if pointer_ref:
                    arg_type = f"{base_type} {pointer_ref}".strip()
                else:
                    arg_type = base_type
            else:
                # Just a type, no name
                arg_type = arg
                arg_name = None

            arguments.append((arg_type, arg_name, default_val))

        return arguments

    def _split_args(self, args_str: str) -> List[str]:
        """Split arguments by comma, respecting brackets."""
        args = []
        current = []
        depth = 0
        angle = 0

        for c in args_str:
            if c in '({[':
                depth += 1
            elif c in ')}]':
                depth -= 1
            elif c == '<':
                angle += 1
            elif c == '>':
                angle -= 1

            if c == ',' and depth == 0 and angle == 0:
                args.append(''.join(current))
                current = []
            else:
                current.append(c)

        if current:
            args.append(''.join(current))

        return args

    def extract_functions(self, public_content: str) -> List[Tuple[str, str, List, bool]]:
        """Extract function declarations from public content."""
        functions = []
        lines = public_content.split('\n')

        i = 0
        while i < len(lines):
            line = lines[i].strip()

            # Skip empty lines and preprocessor directives
            if not line or line.startswith('#'):
                i += 1
                continue

            # Accumulate multi-line declarations
            full_line = line
            while not (';' in full_line or '{' in full_line) and i + 1 < len(lines):
                i += 1
                full_line += ' ' + lines[i].strip()

            # Check if it's a function declaration
            if '(' in full_line and (';' in full_line or '{' in full_line):
                # Extract just the declaration part (before any '{')
                if '{' in full_line:
                    # Inline function - extract declaration before the '{'
                    decl_part = full_line[:full_line.index('{')].strip()

                    # Skip the function body
                    brace_count = full_line.count('{') - full_line.count('}')
                    while brace_count > 0 and i + 1 < len(lines):
                        i += 1
                        brace_count += lines[i].count('{') - lines[i].count('}')

                    # Parse the declaration
                    func = self._parse_function(decl_part)
                    if func:
                        # Mark as inline
                        func = (func[0], func[1], func[2], True)
                        functions.append(func)
                else:
                    # Regular declaration with semicolon
                    func = self._parse_function(full_line)
                    if func:
                        functions.append(func)

            i += 1

        return functions

    def _parse_function(self, decl: str) -> Optional[Tuple[str, str, List, bool]]:
        """Parse a single function declaration."""
        # Remove semicolon
        decl = decl.rstrip(';').strip()

        # Check for inline
        is_inline = 'inline' in decl
        decl = re.sub(r'\binline\b', '', decl).strip()

        # Remove qualifiers
        decl = re.sub(r'\b(virtual|static|explicit)\b', '', decl).strip()

        # Try to match: return_type name(args) [const]
        pattern = r'^([\w\s:<>,\*&]+?)\s+(\w+)\s*\((.*?)\)\s*(?:const)?$'
        match = re.match(pattern, decl, re.DOTALL)

        if not match:
            return None

        return_type = match.group(1).strip()
        func_name = match.group(2).strip()
        args_str = match.group(3).strip()

        arguments = self.parse_arguments(args_str)

        return (return_type, func_name, arguments, is_inline)

    def extract_public_functions(self, class_name: str) -> List:
        """Extract all public functions from a class."""
        class_body = self.extract_class_body(class_name)
        if not class_body:
            print(f"Error: Class '{class_name}' not found")
            return []

        public_content = self.extract_public_sections(class_body)
        if not public_content:
            print(f"Warning: No public section found in class '{class_name}'")
            return []

        return self.extract_functions(public_content)
