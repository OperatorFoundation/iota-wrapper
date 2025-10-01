"""
Generate subcommand - Generate code from database
"""

from generate_h import generate_h_command, setup_generate_h_parser
from generate_cpp import generate_cpp_command, setup_generate_cpp_parser


def setup_generate_parser(subparsers):
    """Setup argument parser for generate command and its subcommands."""
    generate_parser = subparsers.add_parser('generate', help='Generate code from database')
    generate_subparsers = generate_parser.add_subparsers(dest='generate_subcommand', help='Generation type')

    # Setup subcommand parsers
    setup_generate_h_parser(generate_subparsers)
    setup_generate_cpp_parser(generate_subparsers)


def generate_command(args):
    """Route to appropriate generate subcommand."""
    if args.generate_subcommand == 'h':
        generate_h_command(args)
    elif args.generate_subcommand == 'cpp':
        generate_cpp_command(args)
    else:
        print("Error: No generation type specified")
        print("Available subcommands: h, cpp")
