#!/usr/bin/env python3
import sys, os, sqlite3, random, hashlib, pandas as pd, logging
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QStackedWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QLineEdit, QPushButton, QMessageBox, QComboBox, QTableWidget, QTableWidgetItem,
                             QFileDialog, QInputDialog)
from PyQt5.QtGui import QFont, QIcon, QPainter, QPen, QPixmap, QTextDocument
from PyQt5.QtCore import Qt, QTimer, QSize, QRectF
from PyQt5.QtPrintSupport import QPrinter
import pygame

logging.basicConfig(filename='millionaire.log', level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Initialize pygame mixer for sound effects
try:
    pygame.mixer.init()
except pygame.error as e:
    print("Pygame sound system initialization failed:", e)
    pygame.mixer = None

def load_sound(file):
    if pygame.mixer:
        try:
            return pygame.mixer.Sound(file)
        except FileNotFoundError:
            print(f"Sound file {file} not found!")
    return None

clamp_sound = load_sound("clamp.wav")
cry_sound = load_sound("cry.wav")

# Set current directory
script_directory = os.path.dirname(os.path.abspath(__file__))
os.chdir(script_directory)

# ============================
# Database Setup and Helpers
# ============================
DB_NAME = "millionaire.db"

def setup_database():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("PRAGMA foreign_keys = ON")
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE,
        password TEXT,
        added_by_admin BOOLEAN
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        category_name TEXT UNIQUE
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS questions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question TEXT,
        option1 TEXT,
        option2 TEXT,
        option3 TEXT,
        option4 TEXT,
        correct_option INTEGER,
        category_id INTEGER,
        added_by TEXT,
        FOREIGN KEY (category_id) REFERENCES categories (id)
    )
    """)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS teams (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        team_name TEXT UNIQUE,
        score INTEGER DEFAULT 0,
        is_team BOOLEAN DEFAULT 1
    )
    """)
    conn.commit()
    conn.close()

setup_database()

def add_is_team_column():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    try:
        cursor.execute("ALTER TABLE teams ADD COLUMN is_team BOOLEAN DEFAULT 1")
        conn.commit()
    except sqlite3.OperationalError:
        pass
    finally:
        conn.close()

def add_salt_column():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    try:
        cursor.execute("ALTER TABLE users ADD COLUMN salt TEXT")
        conn.commit()
    except sqlite3.OperationalError:
        pass
    finally:
        conn.close()

add_is_team_column()
add_salt_column()

def generate_password_hash(password):
    salt = os.urandom(16)
    hash_value = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 100000)
    return salt.hex(), hash_value.hex()

def register_user(username, password, admin_password):
    if admin_password != "admin123":
        return False
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    salt, hashed = generate_password_hash(password)
    try:
        cursor.execute("INSERT INTO users (username, password, salt, added_by_admin) VALUES (?, ?, ?, ?)",
                       (username, hashed, salt, True))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()

def login_user(username, password):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT password, salt FROM users WHERE username = ?", (username,))
    result = cursor.fetchone()
    conn.close()
    if result:
        stored_hash, salt_hex = result
        salt = bytes.fromhex(salt_hex)
        computed_hash = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 100000).hex()
        return computed_hash == stored_hash
    return False

def get_categories():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT id, category_name FROM categories")
    cats = cursor.fetchall()
    conn.close()
    return cats

def add_category(category_name):
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("INSERT INTO categories (category_name) VALUES (?)", (category_name,))
        conn.commit()
        conn.close()
        return True
    except sqlite3.IntegrityError:
        return False

def add_question(question, options, correct_option, category_id, added_by):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO questions (question, option1, option2, option3, option4, correct_option, category_id, added_by)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (question, options[0], options[1], options[2], options[3], correct_option, category_id, added_by))
    conn.commit()
    conn.close()

def get_questions(category_id=None):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    query = """
    SELECT q.id, q.question, q.option1, q.option2, q.option3, q.option4, q.correct_option, c.category_name
      FROM questions q
      JOIN categories c ON q.category_id = c.id
    """
    params = []
    if category_id:
        query += " WHERE q.category_id = ?"
        params.append(category_id)
    cursor.execute(query, params)
    qs = cursor.fetchall()
    conn.close()
    return qs

def delete_question(question_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM questions WHERE id = ?", (question_id,))
    conn.commit()
    conn.close()

def update_question(question_id, question, options, correct_option, category_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE questions SET question = ?, option1 = ?, option2 = ?, option3 = ?, option4 = ?,
        correct_option = ?, category_id = ? WHERE id = ?
    """, (question, options[0], options[1], options[2], options[3], correct_option, category_id, question_id))
    conn.commit()
    conn.close()

def update_team_score(team_id, new_score):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("UPDATE teams SET score = ? WHERE id = ?", (new_score, team_id))
    conn.commit()
    conn.close()

def get_team_name(team_id):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("SELECT team_name FROM teams WHERE id = ?", (team_id,))
    result = cursor.fetchone()
    conn.close()
    return result[0] if result else "Unknown"

def import_teams_from_excel(filepath):
    try:
        df = pd.read_excel(filepath)
    except Exception as e:
        return f"Failed to read Excel file: {e}"
    required_columns = ["team_name", "score", "is_team"]
    if not all(col in df.columns for col in required_columns):
        return "Excel file must contain columns: team_name, score, is_team"
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    for _, row in df.iterrows():
        team_name = str(row["team_name"]).strip()
        try:
            score = int(row["score"])
        except:
            score = 0
        is_team = 1 if str(row["is_team"]).lower() in ["1", "true", "yes", "team"] else 0
        try:
            cursor.execute("INSERT INTO teams (team_name, score, is_team) VALUES (?, ?, ?)", (team_name, score, is_team))
        except sqlite3.IntegrityError:
            pass
    conn.commit()
    conn.close()
    return "Teams imported successfully!"

def import_questions_from_excel(filepath):
    try:
        df = pd.read_excel(filepath)
    except Exception as e:
        return f"Failed to read Excel file: {e}"
    required_columns = ["question", "option1", "option2", "option3", "option4", "correct_option", "category_name"]
    if not all(col in df.columns for col in required_columns):
        return "Excel file must contain columns: question, option1, option2, option3, option4, correct_option, category_name"
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    for _, row in df.iterrows():
        question_text = row["question"]
        opt1 = row["option1"]
        opt2 = row["option2"]
        opt3 = row["option3"]
        opt4 = row["option4"]
        correct_option = row["correct_option"]
        category_name = str(row["category_name"]).strip()
        added_by = row["added_by"] if "added_by" in df.columns else "admin"
        cursor.execute("SELECT id FROM categories WHERE category_name = ?", (category_name,))
        res = cursor.fetchone()
        if res:
            category_id = res[0]
        else:
            cursor.execute("INSERT INTO categories (category_name) VALUES (?)", (category_name,))
            category_id = cursor.lastrowid
        cursor.execute("""
            INSERT INTO questions (question, option1, option2, option3, option4, correct_option, category_id, added_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (question_text, opt1, opt2, opt3, opt4, correct_option, category_id, added_by))
    conn.commit()
    conn.close()
    return "Questions imported successfully!"

# ============================
# UI Style using QSS (Improved)
# ============================
STYLE_SHEET = """
    QWidget {
        background-color: #34495e;
        color: #ecf0f1;
        font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
    }
    QPushButton {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #5dade2, stop:1 #2471a3);
        border: none;
        border-radius: 15px;
        padding: 10px 20px;
        font-size: 16px;
        min-width: 120px;
        min-height: 40px;
        color: #fff;
    }
    QPushButton:hover {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #85c1e9, stop:1 #2e86c1);
    }
    QPushButton:pressed {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2e86c1, stop:1 #1b4f72);
    }
    QPushButton#optionButton {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #48c9b0, stop:1 #1abc9c);
        border-radius: 15px;
        color: #fff;
        font-size: 16px;
    }
    QPushButton#backButton {
        background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #e74c3c, stop:1 #c0392b);
        border-radius: 15px;
        color: #fff;
    }
    QLineEdit, QComboBox {
        background-color: #fff;
        color: #2c3e50;
        padding: 8px;
        border: 2px solid #bdc3c7;
        border-radius: 8px;
        font-size: 16px;
    }
    QTableWidget {
        background-color: #fff;
        color: #2c3e50;
        gridline-color: #bdc3c7;
        font-size: 14px;
        border-radius: 8px;
    }
    QHeaderView::section {
        background-color: #2c3e50;
        color: #ecf0f1;
        padding: 6px;
        border: none;
    }
"""

# ============================
# CountdownCircle Component
# ============================
class CountdownCircle(QWidget):
    def __init__(self, total_time, parent=None):
        super().__init__(parent)
        self.total_time = total_time
        self.remaining_time = total_time
        self.setMinimumSize(QSize(120, 120))
    def setTime(self, remaining_time):
        self.remaining_time = remaining_time
        self.update()
    def setTotalTime(self, total_time):
        self.total_time = total_time
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        margin = 6
        rect = self.rect().adjusted(margin, margin, -margin, -margin)
        pen = QPen(Qt.gray, 6)
        painter.setPen(pen)
        painter.drawEllipse(rect)
        fraction = self.remaining_time / self.total_time if self.total_time else 0
        start_angle = 90 * 16
        span_angle = -int(360 * fraction * 16)
        pen = QPen(Qt.red, 6)
        painter.setPen(pen)
        painter.drawArc(rect, start_angle, span_angle)
        painter.setPen(Qt.white)
        font = painter.font()
        font.setPointSize(20)
        painter.setFont(font)
        painter.drawText(self.rect(), Qt.AlignCenter, str(self.remaining_time))

# ============================
# UI Widgets
# ============================
class LoginWidget(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        layout = QVBoxLayout()
        title = QLabel("Login")
        title.setFont(QFont("Segoe UI", 30, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        self.username_edit = QLineEdit()
        self.username_edit.setPlaceholderText("Username")
        self.username_edit.setFont(QFont("Segoe UI", 18))
        layout.addWidget(self.username_edit)
        self.password_edit = QLineEdit()
        self.password_edit.setPlaceholderText("Password")
        self.password_edit.setEchoMode(QLineEdit.Password)
        self.password_edit.setFont(QFont("Segoe UI", 18))
        layout.addWidget(self.password_edit)
        btn_layout = QHBoxLayout()
        login_btn = QPushButton("Login")
        login_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        login_btn.clicked.connect(self.login)
        btn_layout.addWidget(login_btn)
        register_btn = QPushButton("Register")
        register_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        register_btn.clicked.connect(lambda: self.parent.change_page("register"))
        btn_layout.addWidget(register_btn)
        layout.addLayout(btn_layout)
        self.setLayout(layout)
    def login(self):
        username = self.username_edit.text().strip()
        password = self.password_edit.text().strip()
        if login_user(username, password):
            self.parent.change_page("main_menu")
        else:
            QMessageBox.critical(self, "Error", "Invalid username or password!")

class RegisterWidget(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        layout = QVBoxLayout()
        title = QLabel("Register")
        title.setFont(QFont("Segoe UI", 30, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        self.username_edit = QLineEdit()
        self.username_edit.setPlaceholderText("Username")
        self.username_edit.setFont(QFont("Segoe UI", 18))
        layout.addWidget(self.username_edit)
        self.password_edit = QLineEdit()
        self.password_edit.setPlaceholderText("Password")
        self.password_edit.setEchoMode(QLineEdit.Password)
        self.password_edit.setFont(QFont("Segoe UI", 18))
        layout.addWidget(self.password_edit)
        self.admin_edit = QLineEdit()
        self.admin_edit.setPlaceholderText("Admin Password")
        self.admin_edit.setEchoMode(QLineEdit.Password)
        self.admin_edit.setFont(QFont("Segoe UI", 18))
        layout.addWidget(self.admin_edit)
        btn_layout = QHBoxLayout()
        reg_btn = QPushButton("Register")
        reg_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        reg_btn.clicked.connect(self.register)
        btn_layout.addWidget(reg_btn)
        back_btn = QPushButton("Back")
        back_btn.setObjectName("backButton")
        back_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        back_btn.clicked.connect(lambda: self.parent.change_page("login"))
        btn_layout.addWidget(back_btn)
        layout.addLayout(btn_layout)
        self.setLayout(layout)
    def register(self):
        username = self.username_edit.text().strip()
        password = self.password_edit.text().strip()
        admin_pass = self.admin_edit.text().strip()
        if register_user(username, password, admin_pass):
            QMessageBox.information(self, "Success", "User registered successfully!")
            self.parent.change_page("login")
        else:
            QMessageBox.critical(self, "Error", "Username already exists or invalid admin password!")

class MainMenuWidget(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        layout = QVBoxLayout()
        title = QLabel("Main Menu")
        title.setFont(QFont("Segoe UI", 30, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        logo = QLabel()
        logo_pixmap = QPixmap("Genial2-1.png")
        if not logo_pixmap.isNull():
            logo.setPixmap(logo_pixmap.scaled(250, 250, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            logo.setStyleSheet("border: 2px solid #ecf0f1; border-radius: 10px; padding: 5px;")
        layout.addWidget(logo, alignment=Qt.AlignCenter)
        qbank_btn = QPushButton("Question Bank")
        qbank_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        qbank_btn.clicked.connect(lambda: self.parent.change_page("question_bank"))
        layout.addWidget(qbank_btn)
        tournament_btn = QPushButton("Tournament")
        tournament_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        tournament_btn.clicked.connect(lambda: self.parent.change_page("mode_selection"))
        layout.addWidget(tournament_btn)
        timer_btn = QPushButton("Timer")
        timer_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        timer_btn.clicked.connect(lambda: self.parent.change_page("timer"))
        layout.addWidget(timer_btn)
        teams_btn = QPushButton("Teams")
        teams_btn.setFont(QFont("Segoe UI", 18))
        teams_btn.clicked.connect(lambda: self.parent.change_page("teams"))
        layout.addWidget(teams_btn)
        self.setLayout(layout)

class QuestionBankWidget(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        layout = QVBoxLayout()
        title = QLabel("Question Bank")
        title.setFont(QFont("Segoe UI", 30, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        self.table = QTableWidget(0, 8)
        headers = ["ID", "Question", "Option1", "Option2", "Option3", "Option4", "Correct", "Category"]
        self.table.setHorizontalHeaderLabels(headers)
        layout.addWidget(self.table)
        self.question_edit = QLineEdit()
        self.question_edit.setPlaceholderText("Enter Question")
        layout.addWidget(self.question_edit)
        self.option1_edit = QLineEdit(); self.option1_edit.setPlaceholderText("Option 1")
        self.option2_edit = QLineEdit(); self.option2_edit.setPlaceholderText("Option 2")
        self.option3_edit = QLineEdit(); self.option3_edit.setPlaceholderText("Option 3")
        self.option4_edit = QLineEdit(); self.option4_edit.setPlaceholderText("Option 4")
        layout.addWidget(self.option1_edit)
        layout.addWidget(self.option2_edit)
        layout.addWidget(self.option3_edit)
        layout.addWidget(self.option4_edit)
        self.correct_combo = QComboBox()
        self.correct_combo.addItems(["1", "2", "3", "4"])
        layout.addWidget(self.correct_combo)
        self.category_combo = QComboBox()
        self.update_categories()
        layout.addWidget(self.category_combo)
        btn_layout = QHBoxLayout()
        add_btn = QPushButton("Add Question")
        add_btn.setFont(QFont("Segoe UI", 18))
        add_btn.clicked.connect(self.add_question)
        btn_layout.addWidget(add_btn)
        modify_btn = QPushButton("Modify Question")
        modify_btn.setFont(QFont("Segoe UI", 18))
        modify_btn.clicked.connect(self.modify_question)
        btn_layout.addWidget(modify_btn)
        delete_btn = QPushButton("Delete Question")
        delete_btn.setFont(QFont("Segoe UI", 18))
        delete_btn.clicked.connect(self.delete_question)
        btn_layout.addWidget(delete_btn)
        import_btn = QPushButton("Import Questions from Excel")
        import_btn.setFont(QFont("Segoe UI", 18))
        import_btn.clicked.connect(self.import_questions)
        btn_layout.addWidget(import_btn)
        export_btn = QPushButton("Export Questions to PDF")
        export_btn.setFont(QFont("Segoe UI", 18))
        export_btn.clicked.connect(self.export_questions)
        btn_layout.addWidget(export_btn)
        back_btn = QPushButton("Back")
        back_btn.setObjectName("backButton")
        back_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        back_btn.clicked.connect(lambda: self.parent.change_page("main_menu"))
        btn_layout.addWidget(back_btn)
        layout.addLayout(btn_layout)
        self.setLayout(layout)
        self.load_questions()
    def update_categories(self):
        cats = get_categories()
        cat_names = [cat[1] for cat in cats] if cats else []
        self.category_combo.clear()
        self.category_combo.addItems(cat_names)
    def load_questions(self):
        self.table.setRowCount(0)
        qs = get_questions()
        for q in qs:
            row = self.table.rowCount()
            self.table.insertRow(row)
            for col, item in enumerate(q):
                self.table.setItem(row, col, QTableWidgetItem(str(item)))
    def add_question(self):
        question = self.question_edit.text().strip()
        opts = [self.option1_edit.text().strip(), self.option2_edit.text().strip(),
                self.option3_edit.text().strip(), self.option4_edit.text().strip()]
        try:
            correct = int(self.correct_combo.currentText())
        except:
            QMessageBox.critical(self, "Error", "Invalid correct option!")
            return
        category = self.category_combo.currentText()
        cats = get_categories()
        cat_id = next((cat[0] for cat in cats if cat[1] == category), None)
        if not all([question] + opts + [correct, cat_id]):
            QMessageBox.critical(self, "Error", "Please fill in all fields!")
            return
        add_question(question, opts, correct, cat_id, "admin")
        QMessageBox.information(self, "Success", "Question added successfully!")
        self.load_questions()
    def modify_question(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.critical(self, "Error", "Select a question to modify!")
            return
        qid = self.table.item(row, 0).text()
        question = self.question_edit.text().strip()
        opts = [self.option1_edit.text().strip(), self.option2_edit.text().strip(),
                self.option3_edit.text().strip(), self.option4_edit.text().strip()]
        try:
            correct = int(self.correct_combo.currentText())
        except:
            QMessageBox.critical(self, "Error", "Invalid correct option!")
            return
        category = self.category_combo.currentText()
        cats = get_categories()
        cat_id = next((cat[0] for cat in cats if cat[1] == category), None)
        if not all([question] + opts + [correct, cat_id]):
            QMessageBox.critical(self, "Error", "Please fill in all fields!")
            return
        update_question(qid, question, opts, correct, cat_id)
        QMessageBox.information(self, "Success", "Question modified successfully!")
        self.load_questions()
    def delete_question(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.critical(self, "Error", "Select a question to delete!")
            return
        qid = self.table.item(row, 0).text()
        delete_question(qid)
        QMessageBox.information(self, "Success", "Question deleted successfully!")
        self.load_questions()
    def import_questions(self):
        filepath, _ = QFileDialog.getOpenFileName(self, "Select Excel File", "", "Excel Files (*.xlsx *.xls)")
        if filepath:
            msg = import_questions_from_excel(filepath)
            QMessageBox.information(self, "Import", msg)
            self.load_questions()
    def export_questions(self):
        filename, _ = QFileDialog.getSaveFileName(self, "Export Questions", "", "PDF Files (*.pdf)")
        if filename:
            if not filename.endswith(".pdf"):
                filename += ".pdf"
            html = "<h1>Question Bank Data</h1><table border='1' cellspacing='0' cellpadding='2'>"
            html += "<tr>"
            for col in range(self.table.columnCount()):
                header_item = self.table.horizontalHeaderItem(col)
                header = header_item.text() if header_item else ""
                html += f"<th>{header}</th>"
            html += "</tr>"
            for row in range(self.table.rowCount()):
                html += "<tr>"
                for col in range(self.table.columnCount()):
                    item = self.table.item(row, col)
                    text = item.text() if item else ""
                    html += f"<td>{text}</td>"
                html += "</tr>"
            html += "</table>"
            doc = QTextDocument()
            doc.setHtml(html)
            printer = QPrinter(QPrinter.HighResolution)
            printer.setOutputFormat(QPrinter.PdfFormat)
            printer.setOutputFileName(filename)
            doc.print_(printer)
            QMessageBox.information(self, "Export", "Questions data exported successfully!")

class TeamsWidget(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        layout = QVBoxLayout()
        title = QLabel("Manage Teams")
        title.setFont(QFont("Segoe UI", 30, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        self.table = QTableWidget(0, 4)
        headers = ["ID", "Team Name", "Score", "Type"]
        self.table.setHorizontalHeaderLabels(headers)
        layout.addWidget(self.table)
        self.name_edit = QLineEdit(); self.name_edit.setPlaceholderText("Team Name")
        layout.addWidget(self.name_edit)
        self.score_edit = QLineEdit(); self.score_edit.setPlaceholderText("Score")
        layout.addWidget(self.score_edit)
        self.type_combo = QComboBox()
        self.type_combo.addItems(["Team", "Individual"])
        layout.addWidget(self.type_combo)
        btn_layout = QHBoxLayout()
        add_btn = QPushButton("Add Team")
        add_btn.setFont(QFont("Segoe UI", 18))
        add_btn.clicked.connect(self.add_team)
        btn_layout.addWidget(add_btn)
        modify_btn = QPushButton("Modify Team")
        modify_btn.setFont(QFont("Segoe UI", 18))
        modify_btn.clicked.connect(self.modify_team)
        btn_layout.addWidget(modify_btn)
        delete_btn = QPushButton("Delete Team")
        delete_btn.setFont(QFont("Segoe UI", 18))
        delete_btn.clicked.connect(self.delete_team)
        btn_layout.addWidget(delete_btn)
        import_btn = QPushButton("Import Teams from Excel")
        import_btn.setFont(QFont("Segoe UI", 18))
        import_btn.clicked.connect(self.import_teams)
        btn_layout.addWidget(import_btn)
        export_btn = QPushButton("Export Teams to PDF")
        export_btn.setFont(QFont("Segoe UI", 18))
        export_btn.clicked.connect(self.export_teams)
        btn_layout.addWidget(export_btn)
        back_btn = QPushButton("Back")
        back_btn.setObjectName("backButton")
        back_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        back_btn.clicked.connect(lambda: self.parent.change_page("main_menu"))
        btn_layout.addWidget(back_btn)
        layout.addLayout(btn_layout)
        self.setLayout(layout)
        self.load_teams()
    def load_teams(self):
        self.table.setRowCount(0)
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("SELECT id, team_name, score, CASE WHEN is_team = 1 THEN 'Team' ELSE 'Individual' END FROM teams")
        rows = cursor.fetchall()
        conn.close()
        for row in rows:
            r = self.table.rowCount()
            self.table.insertRow(r)
            for col, item in enumerate(row):
                self.table.setItem(r, col, QTableWidgetItem(str(item)))
    def add_team(self):
        name = self.name_edit.text().strip()
        score = self.score_edit.text().strip()
        if not name or not score.isdigit():
            QMessageBox.critical(self, "Error", "Enter valid team name and numeric score!")
            return
        team_type = 1 if self.type_combo.currentText() == "Team" else 0
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        try:
            cursor.execute("INSERT INTO teams (team_name, score, is_team) VALUES (?, ?, ?)", (name, int(score), team_type))
            conn.commit()
        except sqlite3.IntegrityError:
            QMessageBox.critical(self, "Error", "Team name already exists!")
            conn.close()
            return
        conn.close()
        self.load_teams()
    def modify_team(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.critical(self, "Error", "Select a team to modify!")
            return
        team_id = self.table.item(row, 0).text()
        name = self.name_edit.text().strip()
        score = self.score_edit.text().strip()
        if not name or not score.isdigit():
            QMessageBox.critical(self, "Error", "Enter valid team name and numeric score!")
            return
        team_type = 1 if self.type_combo.currentText() == "Team" else 0
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("UPDATE teams SET team_name = ?, score = ?, is_team = ? WHERE id = ?", (name, int(score), team_type, team_id))
        conn.commit()
        conn.close()
        self.load_teams()
    def delete_team(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.critical(self, "Error", "Select a team to delete!")
            return
        team_id = self.table.item(row, 0).text()
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM teams WHERE id = ?", (team_id,))
        conn.commit()
        conn.close()
        self.load_teams()
    def import_teams(self):
        filepath, _ = QFileDialog.getOpenFileName(self, "Select Excel File", "", "Excel Files (*.xlsx *.xls)")
        if filepath:
            msg = import_teams_from_excel(filepath)
            QMessageBox.information(self, "Import", msg)
            self.load_teams()
    def export_teams(self):
        filename, _ = QFileDialog.getSaveFileName(self, "Export Teams", "", "PDF Files (*.pdf)")
        if filename:
            if not filename.endswith(".pdf"):
                filename += ".pdf"
            html = "<h1>Teams Data</h1><table border='1' cellspacing='0' cellpadding='2'>"
            html += "<tr>"
            for col in range(self.table.columnCount()):
                header_item = self.table.horizontalHeaderItem(col)
                header = header_item.text() if header_item else ""
                html += f"<th>{header}</th>"
            html += "</tr>"
            for row in range(self.table.rowCount()):
                html += "<tr>"
                for col in range(self.table.columnCount()):
                    item = self.table.item(row, col)
                    text = item.text() if item else ""
                    html += f"<td>{text}</td>"
                html += "</tr>"
            html += "</table>"
            doc = QTextDocument()
            doc.setHtml(html)
            printer = QPrinter(QPrinter.HighResolution)
            printer.setOutputFormat(QPrinter.PdfFormat)
            printer.setOutputFileName(filename)
            doc.print_(printer)
            QMessageBox.information(self, "Export", "Teams data exported successfully!")

class ModeSelectionWidget(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        layout = QVBoxLayout()
        title = QLabel("Tournament Mode Selection")
        title.setFont(QFont("Segoe UI", 30, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        teams_btn = QPushButton("Teams Mode")
        teams_btn.setFont(QFont("Segoe UI", 24, QFont.Bold))
        teams_btn.clicked.connect(lambda: self.parent.change_page("team_selection"))
        layout.addWidget(teams_btn)
        individual_btn = QPushButton("Individual Mode")
        individual_btn.setFont(QFont("Segoe UI", 24, QFont.Bold))
        individual_btn.clicked.connect(lambda: self.parent.change_page("individual_selection"))
        layout.addWidget(individual_btn)
        back_btn = QPushButton("Back")
        back_btn.setObjectName("backButton")
        back_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        back_btn.clicked.connect(lambda: self.parent.change_page("main_menu"))
        layout.addWidget(back_btn)
        self.setLayout(layout)

class TeamSelectionWidget(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        layout = QVBoxLayout()
        title = QLabel("Select Two Teams")
        title.setFont(QFont("Segoe UI", 30, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        h_layout1 = QHBoxLayout()
        label1 = QLabel("Team 1:")
        h_layout1.addWidget(label1)
        self.team1_combo = QComboBox()
        h_layout1.addWidget(self.team1_combo)
        layout.addLayout(h_layout1)
        h_layout2 = QHBoxLayout()
        label2 = QLabel("Team 2:")
        h_layout2.addWidget(label2)
        self.team2_combo = QComboBox()
        h_layout2.addWidget(self.team2_combo)
        layout.addLayout(h_layout2)
        self.load_teams()
        start_btn = QPushButton("Start Tournament")
        start_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        start_btn.clicked.connect(self.start_tournament)
        layout.addWidget(start_btn)
        back_btn = QPushButton("Back")
        back_btn.setObjectName("backButton")
        back_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        back_btn.clicked.connect(lambda: self.parent.change_page("mode_selection"))
        layout.addWidget(back_btn)
        self.setLayout(layout)
    def load_teams(self):
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("SELECT team_name FROM teams WHERE is_team = 1")
        teams = [row[0].strip() for row in cursor.fetchall()]
        conn.close()
        self.team1_combo.clear()
        self.team2_combo.clear()
        self.team1_combo.addItems(teams if teams else ["No Teams Available"])
        self.team2_combo.addItems(teams if teams else ["No Teams Available"])
    def start_tournament(self):
        team1 = self.team1_combo.currentText().strip()
        team2 = self.team2_combo.currentText().strip()
        if not team1 or not team2 or team1 == team2:
            QMessageBox.critical(self, "Error", "Select two different teams!")
            return
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM teams WHERE team_name = ?", (team1,))
        t1 = cursor.fetchone()
        cursor.execute("SELECT id FROM teams WHERE team_name = ?", (team2,))
        t2 = cursor.fetchone()
        conn.close()
        if not t1 or not t2:
            QMessageBox.critical(self, "Error", "Selected teams not found in database!")
            return
        self.parent.tournament_mode = "teams"
        self.parent.selected_team1 = t1[0]
        self.parent.selected_team2 = t2[0]
        self.parent.change_page("tournament")
        self.parent.pages["tournament"].start_tournament()

class IndividualSelectionWidget(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        layout = QVBoxLayout()
        title = QLabel("Select Individual Team")
        title.setFont(QFont("Segoe UI", 30, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        h_layout = QHBoxLayout()
        label = QLabel("Team:")
        h_layout.addWidget(label)
        self.individual_combo = QComboBox()
        self.load_individuals()
        h_layout.addWidget(self.individual_combo)
        layout.addLayout(h_layout)
        start_btn = QPushButton("Start Tournament")
        start_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        start_btn.clicked.connect(self.start_tournament)
        layout.addWidget(start_btn)
        back_btn = QPushButton("Back")
        back_btn.setObjectName("backButton")
        back_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        back_btn.clicked.connect(lambda: self.parent.change_page("mode_selection"))
        layout.addWidget(back_btn)
        self.setLayout(layout)
    def load_individuals(self):
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("SELECT team_name FROM teams WHERE is_team = 0")
        teams = [row[0].strip() for row in cursor.fetchall()]
        conn.close()
        self.individual_combo.clear()
        self.individual_combo.addItems(teams if teams else ["No Individuals Available"])
    def start_tournament(self):
        team = self.individual_combo.currentText().strip()
        if not team or team == "No Individuals Available":
            QMessageBox.critical(self, "Error", "Select a valid team!")
            return
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM teams WHERE team_name = ?", (team,))
        t = cursor.fetchone()
        conn.close()
        if not t:
            QMessageBox.critical(self, "Error", "Selected team not found!")
            return
        self.parent.tournament_mode = "individual"
        self.parent.selected_team1 = t[0]
        self.parent.change_page("tournament")
        self.parent.pages["tournament"].start_tournament()

# ============================
# Tournament Widget with Sidebar
# ============================
class TournamentWidget(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        self.tournament_mode = None  # "teams" or "individual"
        self.current_team = None
        self.team_scores = {}
        self.team_aids_used = {}
        self.current_question_index = 0
        self.total_questions = 0
        self.question = None
        self.timer_seconds = 30
        self.timer = QTimer()
        self.timer.timeout.connect(self.countdown_tick)
        self.init_ui()
    def init_ui(self):
        main_layout = QHBoxLayout()
        left_layout = QVBoxLayout()
        # Timer at the very top
        self.countdown_circle = CountdownCircle(total_time=30)
        timer_layout = QHBoxLayout()
        timer_layout.addWidget(self.countdown_circle, alignment=Qt.AlignLeft)
        left_layout.addLayout(timer_layout)
        # Tournament Title
        title = QLabel("Tournament")
        title.setFont(QFont("Segoe UI", 40, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        left_layout.addWidget(title)
        # Logo
        logo = QLabel()
        logo_pixmap = QPixmap("Genial2-1.png")
        if not logo_pixmap.isNull():
            logo.setPixmap(logo_pixmap.scaled(250, 250, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            logo.setStyleSheet("border: 2px solid #ecf0f1; border-radius: 10px; padding: 5px;")
        left_layout.addWidget(logo, alignment=Qt.AlignCenter)
        # Teams mode labels: matchup and scores
        self.teams_label = QLabel("")
        self.teams_label.setFont(QFont("Segoe UI", 20, QFont.Bold))
        self.teams_label.setAlignment(Qt.AlignCenter)
        left_layout.addWidget(self.teams_label)
        self.score_label = QLabel("")
        self.score_label.setFont(QFont("Segoe UI", 20, QFont.Bold))
        self.score_label.setAlignment(Qt.AlignCenter)
        left_layout.addWidget(self.score_label)
        self.turn_label = QLabel("")
        self.turn_label.setFont(QFont("Segoe UI", 16, QFont.Bold))
        self.turn_label.setAlignment(Qt.AlignCenter)
        left_layout.addWidget(self.turn_label)
        # Category selection
        self.category_combo = QComboBox()
        self.update_categories()
        left_layout.addWidget(self.category_combo)
        # Question Label
        self.question_label = QLabel("")
        self.question_label.setFont(QFont("Segoe UI", 24, QFont.Bold))
        self.question_label.setWordWrap(True)
        self.question_label.setAlignment(Qt.AlignCenter)
        left_layout.addWidget(self.question_label)
        # Option Buttons
        self.options_buttons = []
        options_layout = QHBoxLayout()
        for i in range(4):
            btn = QPushButton("")
            btn.setObjectName("optionButton")
            btn.setFont(QFont("Segoe UI", 20))
            btn.clicked.connect(lambda checked, i=i: self.check_answer(i))
            self.options_buttons.append(btn)
            options_layout.addWidget(btn)
        left_layout.addLayout(options_layout)
        # Aids Buttons
        aids_layout = QHBoxLayout()
        self.phone_btn = QPushButton("Phone a Friend")
        self.phone_btn.clicked.connect(self.phone_a_friend)
        aids_layout.addWidget(self.phone_btn)
        self.fifty_btn = QPushButton("50-50")
        self.fifty_btn.clicked.connect(self.fifty_fifty)
        aids_layout.addWidget(self.fifty_btn)
        left_layout.addLayout(aids_layout)
        # Navigation Buttons
        btn_layout = QHBoxLayout()
        next_btn = QPushButton("Next Question")
        next_btn.setFont(QFont("Segoe UI", 18))
        next_btn.clicked.connect(self.ask_next_question)
        btn_layout.addWidget(next_btn)
        back_btn = QPushButton("Back")
        back_btn.setObjectName("backButton")
        back_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        back_btn.clicked.connect(self.end_tournament)
        btn_layout.addWidget(back_btn)
        left_layout.addLayout(btn_layout)
        main_layout.addLayout(left_layout)
        # Sidebar for points ladder
        self.sidebar_widget = QWidget()
        sidebar_layout = QVBoxLayout()
        sidebar_title = QLabel("Points Ladder")
        sidebar_title.setFont(QFont("Segoe UI", 18, QFont.Bold))
        sidebar_title.setAlignment(Qt.AlignCenter)
        sidebar_layout.addWidget(sidebar_title)
        levels = ['200 🏆🏆', '190', '170', '150 🏆', '140', '120', '100 🏅', '90', '70','50', '40', '20','10']
        self.point_labels = []
        for level in reversed(levels):
            lbl = QLabel(level)
            lbl.setFont(QFont("Segoe UI", 16))
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setStyleSheet("background-color: none; border: 1px solid #ecf0f1; padding: 5px;")
            self.point_labels.append(lbl)
            sidebar_layout.addWidget(lbl)
        sidebar_layout.addStretch()
        self.sidebar_widget.setLayout(sidebar_layout)
        main_layout.addWidget(self.sidebar_widget)
        self.setLayout(main_layout)
    def update_categories(self):
        cats = get_categories()
        cat_names = [cat[1] for cat in cats] if cats else []
        self.category_combo.clear()
        self.category_combo.addItems(cat_names)
    def get_selected_category_id(self):
        selected_category = self.category_combo.currentText()
        cats = get_categories()
        for cat in cats:
            if cat[1] == selected_category:
                return cat[0]
        return None
    def start_tournament(self):
        self.current_question_index = 0
        if self.parent.tournament_mode == "individual":
            self.score_label.setText("Score: 0")
            self.teams_label.hide()
            self.turn_label.hide()
            self.sidebar_widget.show()
        else:
            # Ask the user for number of questions per team
            num, ok = QInputDialog.getInt(self, "Number of Questions", "Enter number of questions for each team:", 1, 1)
            if not ok or num <= 0:
                QMessageBox.critical(self, "Error", "Invalid number of questions!")
                return
            self.total_questions = num * 2
            team1_name = get_team_name(self.parent.selected_team1)
            team2_name = get_team_name(self.parent.selected_team2)
            self.teams_label.setText(f"{team1_name} VS {team2_name}")
            self.score_label.setText("0 VS 0")
            self.turn_label.setText(f"Current Turn: {team1_name}")
            self.teams_label.show()
            self.turn_label.show()
            self.sidebar_widget.hide()
            self.team_scores = {self.parent.selected_team1: 0, self.parent.selected_team2: 0}
            self.team_aids_used = {
                self.parent.selected_team1: {"phone": False, "fifty": False},
                self.parent.selected_team2: {"phone": False, "fifty": False}
            }
            self.current_team = self.parent.selected_team1
        for lbl in self.point_labels:
            lbl.setStyleSheet("background-color: none; border: 1px solid #ecf0f1; padding: 5px;")
        cat_id = self.get_selected_category_id()
        qs = get_questions(category_id=cat_id)
        if qs:
            self.display_question(random.choice(qs))
        else:
            QMessageBox.critical(self, "Error", "No questions available in the selected category!")
    def display_question(self, question):
        self.question = question
        self.question_label.setText(question[1])
        opts = [question[2], question[3], question[4], question[5]]
        correct_idx = question[6] - 1
        for i, btn in enumerate(self.options_buttons):
            btn.setText(opts[i])
            btn.setEnabled(True)
            btn.setStyleSheet("background-color: #007BFF;")
            btn.clicked.disconnect()
            btn.clicked.connect(lambda checked, i=i, c=correct_idx: self.check_answer(i))
        self.timer_seconds = 30
        self.countdown_circle.setTotalTime(30)
        self.countdown_circle.setTime(30)
        self.timer.start(1000)
    def check_answer(self, selected_option):
        self.timer.stop()
        for btn in self.options_buttons:
            btn.setEnabled(False)
        correct_option = self.question[6] - 1
        if self.parent.tournament_mode == "individual":
            if selected_option == correct_option:
                current_score = int(self.score_label.text().split(":")[1].strip())
                current_score += 1
                self.score_label.setText(f"Score: {current_score}")
                self.options_buttons[selected_option].setStyleSheet("background-color: green;")
                if clamp_sound:
                    clamp_sound.play()
            else:
                self.options_buttons[selected_option].setStyleSheet("background-color: red;")
                self.options_buttons[correct_option].setStyleSheet("background-color: green;")
                if cry_sound:
                    cry_sound.play()
            if self.current_question_index < len(self.point_labels):
                self.point_labels[self.current_question_index].setStyleSheet("background-color: green; border: 1px solid #ecf0f1; padding: 5px;")
            self.current_question_index += 1
        else:
            if selected_option == correct_option:
                self.team_scores[self.current_team] += 1
                if clamp_sound:
                    clamp_sound.play()
                self.options_buttons[selected_option].setStyleSheet("background-color: green;")
            else:
                self.options_buttons[selected_option].setStyleSheet("background-color: red;")
                self.options_buttons[correct_option].setStyleSheet("background-color: green;")
                if cry_sound:
                    cry_sound.play()
            team1_name = get_team_name(self.parent.selected_team1)
            team2_name = get_team_name(self.parent.selected_team2)
            score1 = self.team_scores[self.parent.selected_team1]
            score2 = self.team_scores[self.parent.selected_team2]
            self.teams_label.setText(f"{team1_name} VS {team2_name}")
            self.score_label.setText(f"{score1} VS {score2}")
            self.current_team = (self.parent.selected_team2 
                                 if self.current_team == self.parent.selected_team1 
                                 else self.parent.selected_team1)
            self.turn_label.setText(f"Current Turn: {get_team_name(self.current_team)}")
            self.current_question_index += 1
            if self.current_question_index >= self.total_questions:
                self.end_tournament()
                return
        self.timer.start(1000)
    def ask_next_question(self):
        cat_id = self.get_selected_category_id()
        qs = get_questions(category_id=cat_id)
        if qs:
            self.display_question(random.choice(qs))
        else:
            QMessageBox.information(self, "Tournament Over", "No more questions available in the selected category.")
    def countdown_tick(self):
        if self.timer_seconds > 0:
            self.timer_seconds -= 1
            self.countdown_circle.setTime(self.timer_seconds)
        else:
            self.timer.stop()
            QMessageBox.information(self, "Time's Up", "Time's up! Moving to the next question.")
            self.ask_next_question()
    def phone_a_friend(self):
        if self.parent.tournament_mode == "teams":
            if self.team_aids_used[self.current_team]["phone"]:
                QMessageBox.information(self, "Hint", "Phone-a-Friend already used by this team!")
                return
            self.team_aids_used[self.current_team]["phone"] = True
        QMessageBox.information(self, "Phone a Friend", "Your friend suggests one option might be correct...")
    def fifty_fifty(self):
        if self.parent.tournament_mode == "teams":
            if self.team_aids_used[self.current_team]["fifty"]:
                QMessageBox.information(self, "Hint", "50-50 already used by this team!")
                return
            self.team_aids_used[self.current_team]["fifty"] = True
        QMessageBox.information(self, "50-50", "Two incorrect options removed (hypothetically).")
    def end_tournament(self):
        self.timer.stop()
        if self.parent.tournament_mode == "teams":
            team1_name = get_team_name(self.parent.selected_team1)
            team2_name = get_team_name(self.parent.selected_team2)
            score1 = self.team_scores[self.parent.selected_team1]
            score2 = self.team_scores[self.parent.selected_team2]
            msg = f"Final Score:\n{team1_name} VS {team2_name}\n{score1} VS {score2}"
        else:
            msg = f"Final Score:\n{get_team_name(self.parent.selected_team1)}: {self.score_label.text().split(':')[1].strip()}"
        QMessageBox.information(self, "Tournament Over", msg)
        self.parent.change_page("main_menu")

class TimerWidget(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        self.seconds_left = 0
        self.timer = QTimer()
        self.timer.timeout.connect(self.countdown)
        layout = QVBoxLayout()
        title = QLabel("Timer")
        title.setFont(QFont("Segoe UI", 30, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        logo = QLabel()
        logo_pixmap = QPixmap("Genial2-1.png")
        if not logo_pixmap.isNull():
            logo.setPixmap(logo_pixmap.scaled(250, 250, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            logo.setStyleSheet("border: 2px solid #ecf0f1; border-radius: 10px; padding: 5px;")
        layout.addWidget(logo, alignment=Qt.AlignCenter)
        self.time_edit = QLineEdit()
        self.time_edit.setPlaceholderText("Enter time in seconds")
        layout.addWidget(self.time_edit)
        self.countdown_circle = CountdownCircle(total_time=30)
        layout.addWidget(self.countdown_circle, alignment=Qt.AlignCenter)
        btn_layout = QHBoxLayout()
        start_btn = QPushButton("Start Timer")
        start_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        start_btn.clicked.connect(self.start_timer)
        btn_layout.addWidget(start_btn)
        stop_btn = QPushButton("Stop Timer")
        stop_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        stop_btn.clicked.connect(self.stop_timer)
        btn_layout.addWidget(stop_btn)
        back_btn = QPushButton("Back")
        back_btn.setObjectName("backButton")
        back_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        back_btn.clicked.connect(lambda: self.parent.change_page("main_menu"))
        btn_layout.addWidget(back_btn)
        layout.addLayout(btn_layout)
        self.setLayout(layout)
    def start_timer(self):
        try:
            self.seconds_left = int(self.time_edit.text())
        except:
            QMessageBox.critical(self, "Error", "Enter a valid number!")
            return
        self.countdown_circle.setTotalTime(self.seconds_left)
        self.countdown_circle.setTime(self.seconds_left)
        self.timer.start(1000)
    def countdown(self):
        if self.seconds_left > 0:
            self.seconds_left -= 1
            self.countdown_circle.setTime(self.seconds_left)
        else:
            self.timer.stop()
            QMessageBox.information(self, "Timer", "Time's up!")
    def stop_timer(self):
        self.timer.stop()
        self.countdown_circle.setTime(0)

# ============================
# Main Window
# ============================
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Who Wants to Be a Millionaire - PyQt5 Edition")
        self.setWindowIcon(QIcon())
        self.resize(800, 600)
        container = QWidget()
        main_layout = QVBoxLayout()
        self.stack = QStackedWidget()
        main_layout.addWidget(self.stack)
        footer = QLabel("Coded by ENG.Abdalrahman Hossam Othman | Genial Mas 2025")
        footer.setAlignment(Qt.AlignCenter)
        footer.setFont(QFont("Segoe UI", 16, QFont.Bold))
        footer.setStyleSheet("background-color: #e74c3c; color: white; padding: 10px;")
        main_layout.addWidget(footer)
        container.setLayout(main_layout)
        self.setCentralWidget(container)
        self.tournament_mode = None
        self.selected_team1 = None
        self.selected_team2 = None
        self.pages = {}
        self.init_pages()
    def init_pages(self):
        self.pages["login"] = LoginWidget(self)
        self.pages["register"] = RegisterWidget(self)
        self.pages["main_menu"] = MainMenuWidget(self)
        self.pages["question_bank"] = QuestionBankWidget(self)
        self.pages["teams"] = TeamsWidget(self)
        self.pages["mode_selection"] = ModeSelectionWidget(self)
        self.pages["team_selection"] = TeamSelectionWidget(self)
        self.pages["individual_selection"] = IndividualSelectionWidget(self)
        self.pages["tournament"] = TournamentWidget(self)
        self.pages["timer"] = TimerWidget(self)
        for page in self.pages.values():
            self.stack.addWidget(page)
        self.change_page("login")
    def change_page(self, page_name):
        if page_name in self.pages:
            self.stack.setCurrentWidget(self.pages[page_name])
        else:
            QMessageBox.critical(self, "Error", f"Page {page_name} not found!")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE_SHEET)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
