"""
Database management for C++ function extraction
"""

import sqlite3
from typing import List, Tuple, Optional

class DatabaseManager:
  """Manages SQLite database operations for storing C++ class information."""

  def __init__(self, db_path: str = "cpp_functions.db"):
    self.db_path = db_path
    self.conn = None

  def __enter__(self):
    self.conn = sqlite3.connect(self.db_path)
    self.create_tables()
    return self

  def __exit__(self, exc_type, exc_val, exc_tb):
    if self.conn:
      self.conn.close()

  def create_tables(self):
    """Create database schema for classes, functions, and arguments."""
    cursor = self.conn.cursor()

    cursor.execute("""
                   CREATE TABLE IF NOT EXISTS classes
                   (
                       id
                       INTEGER
                       PRIMARY
                       KEY
                       AUTOINCREMENT,
                       name
                       TEXT
                       NOT
                       NULL
                       UNIQUE,
                       header_file
                       TEXT
                       NOT
                       NULL
                   )
                   """)

    cursor.execute("""
                   CREATE TABLE IF NOT EXISTS functions
                   (
                       id
                       INTEGER
                       PRIMARY
                       KEY
                       AUTOINCREMENT,
                       class_id
                       INTEGER
                       NOT
                       NULL,
                       name
                       TEXT
                       NOT
                       NULL,
                       return_type
                       TEXT
                       NOT
                       NULL,
                       is_inline
                       INTEGER
                       DEFAULT
                       0,
                       FOREIGN
                       KEY
                   (
                       class_id
                   ) REFERENCES classes
                   (
                       id
                   )
                       )
                   """)

    cursor.execute("""
                   CREATE TABLE IF NOT EXISTS arguments
                   (
                       id
                       INTEGER
                       PRIMARY
                       KEY
                       AUTOINCREMENT,
                       function_id
                       INTEGER
                       NOT
                       NULL,
                       position
                       INTEGER
                       NOT
                       NULL,
                       arg_type
                       TEXT
                       NOT
                       NULL,
                       arg_name
                       TEXT,
                       default_value
                       TEXT,
                       FOREIGN
                       KEY
                   (
                       function_id
                   ) REFERENCES functions
                   (
                       id
                   )
                       )
                   """)

    self.conn.commit()

  def add_class(self, class_name: str, header_file: str) -> int:
    """Add a class to the database and return its ID."""
    cursor = self.conn.cursor()
    cursor.execute(
      "INSERT OR IGNORE INTO classes (name, header_file) VALUES (?, ?)",
      (class_name, header_file)
    )
    self.conn.commit()

    cursor.execute("SELECT id FROM classes WHERE name = ?", (class_name,))
    return cursor.fetchone()[0]

  def add_function(self, class_id: int, func_name: str, return_type: str,
                   arguments: List[Tuple[str, Optional[str], Optional[str]]], is_inline: bool = False) -> None:
    """Add a function and its arguments to the database."""
    cursor = self.conn.cursor()

    try:
      cursor.execute(
        "INSERT INTO functions (class_id, name, return_type, is_inline) VALUES (?, ?, ?, ?)",
        (class_id, func_name, return_type, 1 if is_inline else 0)
      )
      function_id = cursor.lastrowid

      for position, (arg_type, arg_name, default_val) in enumerate(arguments):
        cursor.execute(
          "INSERT INTO arguments (function_id, position, arg_type, arg_name, default_value) VALUES (?, ?, ?, ?, ?)",
          (function_id, position, arg_type, arg_name, default_val)
        )

      self.conn.commit()
    except sqlite3.IntegrityError:
      pass
