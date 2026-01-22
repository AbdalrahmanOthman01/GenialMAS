import sqlite3
import hashlib
import os
import pandas as pd
import logging
from config import Config

class Database:
    def __init__(self):
        self.db_path = Config.DATABASE_URI
        self.setup_database()

    def get_connection(self):
        return sqlite3.connect(self.db_path)

    def setup_database(self):
        """Initialize database tables and constraints"""
        conn = self.get_connection()
        conn.execute("PRAGMA foreign_keys = ON")
        cursor = conn.cursor()

        # Users table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            salt TEXT NOT NULL,
            added_by_admin BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)

        # Categories table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category_name TEXT UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)

        # Questions table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question TEXT NOT NULL,
            option1 TEXT NOT NULL,
            option2 TEXT NOT NULL,
            option3 TEXT NOT NULL,
            option4 TEXT NOT NULL,
            correct_option INTEGER NOT NULL CHECK(correct_option BETWEEN 1 AND 4),
            category_id INTEGER NOT NULL,
            added_by TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (category_id) REFERENCES categories (id) ON DELETE CASCADE
        )
        """)

        # Teams table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS teams (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            team_name TEXT UNIQUE NOT NULL,
            score INTEGER DEFAULT 0,
            is_team BOOLEAN DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)

        conn.commit()
        conn.close()

        # Add columns if they don't exist
        self._add_columns()

    def _add_columns(self):
        """Add missing columns to existing tables"""
        conn = self.get_connection()
        cursor = conn.cursor()

        # Check and add columns
        # For teams table
        cursor.execute("PRAGMA table_info(teams)")
        columns = [row[1] for row in cursor.fetchall()]
        if 'is_team' not in columns:
            try:
                cursor.execute("ALTER TABLE teams ADD COLUMN is_team BOOLEAN DEFAULT 1")
            except sqlite3.OperationalError:
                pass

        # For users table
        cursor.execute("PRAGMA table_info(users)")
        columns = [row[1] for row in cursor.fetchall()]
        if 'salt' not in columns:
            try:
                cursor.execute("ALTER TABLE users ADD COLUMN salt TEXT")
            except sqlite3.OperationalError:
                pass

        # For questions table
        cursor.execute("PRAGMA table_info(questions)")
        columns = [row[1] for row in cursor.fetchall()]
        if 'created_at' not in columns:
            try:
                cursor.execute("ALTER TABLE questions ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
            except sqlite3.OperationalError:
                pass

        conn.commit()
        conn.close()

    def generate_password_hash(self, password):
        """Generate salted hash for password"""
        salt = os.urandom(16)
        hash_value = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 100000)
        return salt.hex(), hash_value.hex()

    def verify_password(self, stored_hash, salt_hex, password):
        """Verify password against stored hash"""
        salt = bytes.fromhex(salt_hex)
        computed_hash = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 100000).hex()
        return computed_hash == stored_hash

    # User operations
    def register_user(self, username, password, admin_password):
        if admin_password != "admin123":
            return False, "Invalid admin password"

        conn = self.get_connection()
        cursor = conn.cursor()
        salt, hashed = self.generate_password_hash(password)

        try:
            cursor.execute("""
                INSERT INTO users (username, password, salt, added_by_admin)
                VALUES (?, ?, ?, ?)
            """, (username, hashed, salt, True))
            conn.commit()
            logging.info(f"User registered: {username}")
            return True, "User registered successfully"
        except sqlite3.IntegrityError:
            return False, "Username already exists"
        except Exception as e:
            logging.error(f"Registration error: {e}")
            return False, "Registration failed"
        finally:
            conn.close()

    def authenticate_user(self, username, password):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT password, salt FROM users WHERE username = ?", (username,))
        result = cursor.fetchone()
        conn.close()

        if result:
            stored_hash, salt_hex = result
            if self.verify_password(stored_hash, salt_hex, password):
                logging.info(f"User login successful: {username}")
                return True
            else:
                logging.warning(f"Failed login attempt for user: {username}")
        return False

    # Category operations
    def get_categories(self):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT id, category_name FROM categories ORDER BY category_name")
        cats = cursor.fetchall()
        conn.close()
        return cats

    def add_category(self, category_name):
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO categories (category_name) VALUES (?)", (category_name,))
            conn.commit()
            return True, "Category added successfully"
        except sqlite3.IntegrityError:
            return False, "Category already exists"
        except Exception as e:
            logging.error(f"Add category error: {e}")
            return False, "Failed to add category"
        finally:
            conn.close()

    # Question operations
    def get_questions(self, category_id=None, limit=None):
        conn = self.get_connection()
        cursor = conn.cursor()
        query = """
        SELECT q.id, q.question, q.option1, q.option2, q.option3, q.option4,
               q.correct_option, c.category_name, q.added_by
        FROM questions q
        JOIN categories c ON q.category_id = c.id
        """
        params = []

        if category_id:
            query += " WHERE q.category_id = ?"
            params.append(category_id)

        # Order by created_at if it exists, otherwise by id
        cursor.execute("PRAGMA table_info(questions)")
        columns = [row[1] for row in cursor.fetchall()]
        if 'created_at' in columns:
            query += " ORDER BY q.created_at DESC"
        else:
            query += " ORDER BY q.id DESC"

        if limit:
            query += " LIMIT ?"
            params.append(limit)

        cursor.execute(query, params)
        questions = cursor.fetchall()
        conn.close()
        return questions

    def add_question(self, question, options, correct_option, category_id, added_by):
        if not all([question.strip()] + [opt.strip() for opt in options]):
            return False, "All fields are required"

        if correct_option not in [1, 2, 3, 4]:
            return False, "Invalid correct option"

        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("""
                INSERT INTO questions (question, option1, option2, option3, option4,
                                     correct_option, category_id, added_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (question, options[0], options[1], options[2], options[3],
                  correct_option, category_id, added_by))
            conn.commit()
            return True, "Question added successfully"
        except Exception as e:
            logging.error(f"Add question error: {e}")
            return False, "Failed to add question"
        finally:
            conn.close()

    def delete_question(self, question_id, user):
        conn = self.get_connection()
        cursor = conn.cursor()

        # Check if user can delete (admin or added by user)
        cursor.execute("SELECT added_by FROM questions WHERE id = ?", (question_id,))
        result = cursor.fetchone()

        if not result:
            conn.close()
            return False, "Question not found"

        if result[0] != user and not self.is_admin(user):
            conn.close()
            return False, "Permission denied"

        try:
            cursor.execute("DELETE FROM questions WHERE id = ?", (question_id,))
            conn.commit()
            return True, "Question deleted successfully"
        except Exception as e:
            logging.error(f"Delete question error: {e}")
            return False, "Failed to delete question"
        finally:
            conn.close()

    def is_admin(self, username):
        # For simplicity, check if user exists and was added by admin
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT added_by_admin FROM users WHERE username = ?", (username,))
        result = cursor.fetchone()
        conn.close()
        return result and result[0]

    # Team operations
    def get_teams(self, is_team=None):
        conn = self.get_connection()
        cursor = conn.cursor()
        query = "SELECT id, team_name, score, is_team FROM teams"
        params = []

        if is_team is not None:
            query += " WHERE is_team = ?"
            params.append(is_team)

        query += " ORDER BY team_name"
        cursor.execute(query, params)
        teams = cursor.fetchall()
        conn.close()
        return teams

    def add_team(self, team_name, score, is_team):
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("""
                INSERT INTO teams (team_name, score, is_team)
                VALUES (?, ?, ?)
            """, (team_name, score, is_team))
            conn.commit()
            return True, "Team added successfully"
        except sqlite3.IntegrityError:
            return False, "Team name already exists"
        except Exception as e:
            logging.error(f"Add team error: {e}")
            return False, "Failed to add team"
        finally:
            conn.close()

    def update_team_score(self, team_id, new_score):
        conn = self.get_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("UPDATE teams SET score = ? WHERE id = ?", (new_score, team_id))
            conn.commit()
            return True
        except Exception as e:
            logging.error(f"Update team score error: {e}")
            return False
        finally:
            conn.close()

    def get_team_name(self, team_id):
        conn = self.get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT team_name FROM teams WHERE id = ?", (team_id,))
        result = cursor.fetchone()
        conn.close()
        return result[0] if result else "Unknown"

    # Import/Export operations
    def import_questions_from_excel(self, filepath, added_by):
        try:
            df = pd.read_excel(filepath)
        except Exception as e:
            return False, f"Failed to read Excel file: {e}"

        required_columns = ["question", "option1", "option2", "option3", "option4",
                          "correct_option", "category_name"]

        if not all(col in df.columns for col in required_columns):
            return False, "Excel file must contain required columns"

        conn = self.get_connection()
        cursor = conn.cursor()
        imported_count = 0

        for _, row in df.iterrows():
            try:
                question_text = str(row["question"]).strip()
                opts = [str(row[f"option{i}"]).strip() for i in range(1, 5)]
                correct_option = int(row["correct_option"])
                category_name = str(row["category_name"]).strip()

                # Get or create category
                cursor.execute("SELECT id FROM categories WHERE category_name = ?",
                             (category_name,))
                cat_result = cursor.fetchone()

                if cat_result:
                    category_id = cat_result[0]
                else:
                    cursor.execute("INSERT INTO categories (category_name) VALUES (?)",
                                 (category_name,))
                    category_id = cursor.lastrowid

                cursor.execute("""
                    INSERT INTO questions (question, option1, option2, option3, option4,
                                         correct_option, category_id, added_by)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (question_text, *opts, correct_option, category_id, added_by))

                imported_count += 1

            except Exception as e:
                logging.warning(f"Failed to import row: {e}")
                continue

        conn.commit()
        conn.close()

        return True, f"Successfully imported {imported_count} questions"

    def import_teams_from_excel(self, filepath):
        try:
            df = pd.read_excel(filepath)
        except Exception as e:
            return False, f"Failed to read Excel file: {e}"

        required_columns = ["team_name", "score", "is_team"]
        if not all(col in df.columns for col in required_columns):
            return False, "Excel file must contain team_name, score, is_team columns"

        conn = self.get_connection()
        cursor = conn.cursor()
        imported_count = 0

        for _, row in df.iterrows():
            try:
                team_name = str(row["team_name"]).strip()
                score = int(row["score"])
                is_team = 1 if str(row["is_team"]).lower() in ["1", "true", "yes", "team"] else 0

                cursor.execute("""
                    INSERT INTO teams (team_name, score, is_team)
                    VALUES (?, ?, ?)
                """, (team_name, score, is_team))

                imported_count += 1

            except sqlite3.IntegrityError:
                continue  # Skip duplicates
            except Exception as e:
                logging.warning(f"Failed to import team row: {e}")
                continue

        conn.commit()
        conn.close()

        return True, f"Successfully imported {imported_count} teams"

# Global database instance
db = Database()
