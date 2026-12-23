from __future__ import annotations

import os
import sys
import sqlite3
import hashlib
import secrets
import shutil
import glob
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, date, timedelta
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import calendar as pycalendar


def app_base_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

def resource_path(name):
    base = getattr(sys, '_MEIPASS', app_base_dir())
    path = os.path.join(base, name)
    if os.path.exists(path):
        return path
    return os.path.join(app_base_dir(), name)

APP_DIR = app_base_dir()
DEFAULT_DB_PATH = os.path.join(APP_DIR, 'diaries.sqlite')
DB_LOCATION_CONFIG = os.path.join(APP_DIR, 'db_location.txt')


def resolve_db_path() -> str:
    """Read the database path from db_location.txt, when set."""
    try:
        with open(DB_LOCATION_CONFIG, 'r', encoding='utf-8-sig') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    return line
    except OSError:
        try:
            with open(DB_LOCATION_CONFIG, 'w', encoding='utf-8') as f:
                f.write(
                    '# Укажите путь к файлу SQLite в отдельной строке.\n'
                    '# По умолчанию diaries.sqlite хранится рядом с программой.\n'
                )
        except OSError:
            pass
    return DEFAULT_DB_PATH


BACKUP_DIR = os.path.join(APP_DIR, 'backups')


def backup_database(db_path: str, keep: int = 30):
    """Keep up to 30 startup backups by default."""
    try:
        if not os.path.exists(db_path):
            return
        os.makedirs(BACKUP_DIR, exist_ok=True)
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        dest = os.path.join(BACKUP_DIR, f'diaries_{stamp}.sqlite')
        shutil.copy2(db_path, dest)
        backups = sorted(glob.glob(os.path.join(BACKUP_DIR, 'diaries_*.sqlite')))
        for old in backups[:-keep]:
            try:
                os.remove(old)
            except OSError:
                pass
    except OSError:
        pass


def hash_password(password: str, salt: bytes | None = None) -> tuple[str, str]:
    if salt is None:
        salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, 200_000)
    return digest.hex(), salt.hex()


def verify_password(password: str, hash_hex: str, salt_hex: str) -> bool:
    salt = bytes.fromhex(salt_hex)
    digest, _ = hash_password(password, salt)
    return secrets.compare_digest(digest, hash_hex)

DEPARTMENTS = (
    'Кардиологическое отделение',
    'Неврологическое отделение',
    'Терапевтическое отделение',
    'Травматологическое отделение',
    'Хирургическое отделение',
)

PLACEHOLDER_FG = '#7d8aa0'
NORMAL_FG = '#111a2b'
ENTRY_BG = '#f6f9fc'


class PlaceholderEntry(tk.Entry):
    def __init__(self, master=None, placeholder='', textvariable=None, **kwargs):
        self.real_var = textvariable or tk.StringVar()
        super().__init__(master, textvariable=self.real_var, **kwargs)
        self.placeholder = placeholder
        self._placeholder_visible = False
        self.default_fg = kwargs.get('fg', NORMAL_FG)
        self.bind('<FocusIn>', self._on_focus_in)
        self.bind('<FocusOut>', self._on_focus_out)
        self.bind('<KeyRelease>', self._sync_flag)
        self.after(50, self._show_placeholder_if_needed)

    def _sync_flag(self, _event=None):
        self._placeholder_visible = (self.real_var.get() == self.placeholder and self.cget('fg') == PLACEHOLDER_FG)

    def _on_focus_in(self, _event=None):
        if self._placeholder_visible:
            self.real_var.set('')
            self.config(fg=self.default_fg)
            self._placeholder_visible = False

    def _on_focus_out(self, _event=None):
        self._show_placeholder_if_needed()

    def _show_placeholder_if_needed(self):
        if not self.real_var.get():
            self.real_var.set(self.placeholder)
            self.config(fg=PLACEHOLDER_FG)
            self._placeholder_visible = True
        elif not self._placeholder_visible:
            self.config(fg=self.default_fg)

    def get_value(self):
        return '' if self._placeholder_visible else self.real_var.get()

    def set_value(self, value: str):
        self.real_var.set(value or '')
        self._placeholder_visible = False
        self.config(fg=self.default_fg)
        self._show_placeholder_if_needed()


class TextField(tk.Text):
    def get_value(self):
        return self.get('1.0', 'end-1c')

    def set_value(self, value: str):
        self.delete('1.0', tk.END)
        if value:
            self.insert('1.0', value)
        self.edit_modified(False)


class Tooltip:
    def __init__(self, widget, text: str):
        self.widget = widget
        self.text = text
        self.tip = None
        widget.bind('<Enter>', self._show, add='+')
        widget.bind('<Leave>', self._hide, add='+')

    def _show(self, _event=None):
        if self.tip or not self.text:
            return
        x = self.widget.winfo_rootx() + 10
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f'+{x}+{y}')
        tk.Label(self.tip, text=self.text, bg='#111827', fg='white', font=('Segoe UI', 9), padx=8, pady=4).pack()

    def _hide(self, _event=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None


def bind_clipboard_shortcuts(root):
    # Windows virtual-key codes preserve the shortcuts on Russian layouts.
    # Each Tk root needs its own bindings.
    def handler(event):
        widget = event.widget
        code = event.keycode
        if code == 67:
            widget.event_generate('<<Copy>>')
        elif code == 86:
            widget.event_generate('<<Paste>>')
        elif code == 88:
            widget.event_generate('<<Cut>>')
        elif code == 65:
            if isinstance(widget, tk.Text):
                widget.tag_add('sel', '1.0', 'end-1c')
            else:
                widget.select_range(0, 'end')
                widget.icursor('end')
        else:
            return None
        return 'break'

    root.bind_class('Entry', '<Control-Key>', handler)
    root.bind_class('Text', '<Control-Key>', handler)


def apply_window_icon(win):
    icon_path = resource_path('icon.ico')
    if os.path.exists(icon_path):
        try:
            win.iconbitmap(icon_path)
        except Exception:
            pass


class FlatPanel(tk.Frame):
    def __init__(self, parent, border='#dbe4ee', padding=12, accent_left=False, accent='#2563eb'):
        super().__init__(parent, bg='white', highlightthickness=1, highlightbackground=border, highlightcolor=border, bd=0)
        # Configure the style in this panel's Tk interpreter.
        ttk.Style(parent).configure('Card.TFrame', background='white')
        if accent_left:
            tk.Frame(self, bg=accent, width=3).pack(side='left', fill='y')
        self.body = ttk.Frame(self, style='Card.TFrame', padding=padding)
        self.body.pack(side='left', fill='both', expand=True)


def parse_date_flexible(value: str) -> date:
    value = (value or '').strip()
    if not value:
        raise ValueError('empty date')
    patterns = [
        '%Y-%m-%d', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M',
        '%d.%m.%Y', '%d.%m.%Y %H:%M:%S', '%d.%m.%Y %H:%M',
    ]
    for fmt in patterns:
        try:
            return datetime.strptime(value, fmt).date()
        except Exception:
            pass
    return datetime.fromisoformat(value).date()


def parse_datetime_flexible(value: str) -> datetime:
    value = (value or '').strip()
    if not value:
        raise ValueError('empty datetime')
    patterns = [
        '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d',
        '%d.%m.%Y %H:%M:%S', '%d.%m.%Y %H:%M', '%d.%m.%Y',
    ]
    for fmt in patterns:
        try:
            dt = datetime.strptime(value, fmt)
            if fmt in ('%Y-%m-%d', '%d.%m.%Y'):
                return datetime.combine(dt.date(), datetime.min.time())
            return dt
        except Exception:
            pass
    return datetime.fromisoformat(value)


@dataclass
class Patient:
    id: int
    full_name: str
    birth_date: date

    def __str__(self):
        return self.full_name


@dataclass
class User:
    id: int
    username: str
    full_name: str
    is_admin: bool
    department: str = ''


@dataclass
class DiaryEntry:
    id: int
    patient_id: int
    visit_datetime: datetime
    department: str = ''
    history_no: str = ''
    doctor: str = ''
    pulse: int | None = None
    bp_sys: int | None = None
    bp_dia: int | None = None
    rr: int | None = None
    spo2: int | None = None
    temperature: float | None = None
    complaints: str = ''
    objective: str = ''
    notes: str = ''
    final_diagnosis: str = ''
    is_joint_exam: bool = False
    is_epicrisis: bool = False


class Repository:
    def __init__(self, db_path: str | None = None):
        self.db_path = resolve_db_path() if db_path is None else db_path
        self.ensure_db()

    @contextmanager
    def connect(self):
        # Allow time for another process to release a write lock.
        con = sqlite3.connect(self.db_path, timeout=10.0)
        con.row_factory = sqlite3.Row
        try:
            with con:
                yield con
        finally:
            con.close()

    def ensure_db(self):
        with self.connect() as con:
            con.execute('''
                CREATE TABLE IF NOT EXISTS Patients(
                    Id INTEGER PRIMARY KEY AUTOINCREMENT,
                    FullName TEXT NOT NULL,
                    BirthDate TEXT NOT NULL
                )
            ''')
            con.execute('''
                CREATE TABLE IF NOT EXISTS Entries(
                    Id INTEGER PRIMARY KEY AUTOINCREMENT,
                    PatientId INTEGER NOT NULL,
                    VisitDateTime TEXT NOT NULL,
                    Department TEXT,
                    HistoryNo TEXT,
                    Doctor TEXT,
                    Pulse INTEGER,
                    BpSys INTEGER,
                    BpDia INTEGER,
                    Rr INTEGER,
                    SpO2 INTEGER,
                    Temperature REAL,
                    Complaints TEXT,
                    Objective TEXT,
                    Notes TEXT,
                    FOREIGN KEY(PatientId) REFERENCES Patients(Id)
                )
            ''')
            con.execute('''
                CREATE TABLE IF NOT EXISTS Users(
                    Id INTEGER PRIMARY KEY AUTOINCREMENT,
                    Username TEXT NOT NULL UNIQUE,
                    PasswordHash TEXT NOT NULL,
                    PasswordSalt TEXT NOT NULL,
                    FullName TEXT NOT NULL,
                    IsAdmin INTEGER NOT NULL DEFAULT 0,
                    CreatedAt TEXT NOT NULL
                )
            ''')
            cols = {row['name'] for row in con.execute('PRAGMA table_info(Entries)').fetchall()}
            if 'Temperature' not in cols:
                con.execute('ALTER TABLE Entries ADD COLUMN Temperature REAL')
            if 'FinalDiagnosis' not in cols:
                con.execute('ALTER TABLE Entries ADD COLUMN FinalDiagnosis TEXT')
            if 'IsJointExam' not in cols:
                con.execute('ALTER TABLE Entries ADD COLUMN IsJointExam INTEGER NOT NULL DEFAULT 0')
            if 'IsEpicrisis' not in cols:
                con.execute('ALTER TABLE Entries ADD COLUMN IsEpicrisis INTEGER NOT NULL DEFAULT 0')
            pat_cols = {row['name'] for row in con.execute('PRAGMA table_info(Patients)').fetchall()}
            if 'OwnerId' not in pat_cols:
                con.execute('ALTER TABLE Patients ADD COLUMN OwnerId INTEGER')
            user_cols = {row['name'] for row in con.execute('PRAGMA table_info(Users)').fetchall()}
            if 'Department' not in user_cols:
                con.execute('ALTER TABLE Users ADD COLUMN Department TEXT')
            con.execute('''
                CREATE TABLE IF NOT EXISTS DepartmentHeads(
                    Department TEXT PRIMARY KEY,
                    HeadName TEXT NOT NULL DEFAULT ''
                )
            ''')
            con.execute('CREATE INDEX IF NOT EXISTS IX_Entries_PatientId ON Entries(PatientId)')
            con.execute('CREATE INDEX IF NOT EXISTS IX_Entries_PatientDate ON Entries(PatientId, VisitDateTime)')
            con.execute('CREATE INDEX IF NOT EXISTS IX_Patients_OwnerId ON Patients(OwnerId)')

    def get_user_count(self) -> int:
        with self.connect() as con:
            return con.execute('SELECT COUNT(1) AS Cnt FROM Users').fetchone()['Cnt']

    @staticmethod
    def _user_from_row(row) -> User:
        return User(row['Id'], row['Username'], row['FullName'], bool(row['IsAdmin']), row['Department'] or '')

    def list_users(self):
        with self.connect() as con:
            rows = con.execute('SELECT Id, Username, FullName, IsAdmin, Department FROM Users ORDER BY FullName').fetchall()
        return [self._user_from_row(r) for r in rows]

    def count_admins(self) -> int:
        with self.connect() as con:
            return con.execute('SELECT COUNT(1) AS Cnt FROM Users WHERE IsAdmin=1').fetchone()['Cnt']

    def create_user(self, username: str, password: str, full_name: str, is_admin: bool, department: str = '') -> User:
        username = (username or '').strip()
        full_name = (full_name or '').strip()
        department = (department or '').strip()
        if not username or not password or not full_name:
            raise ValueError('username/password/full_name required')
        pwd_hash, salt = hash_password(password)
        with self.connect() as con:
            existing = con.execute('SELECT Id FROM Users WHERE Username=?', (username,)).fetchone()
            if existing:
                raise ValueError(f'Логин «{username}» уже занят')
            cur = con.execute(
                'INSERT INTO Users(Username, PasswordHash, PasswordSalt, FullName, IsAdmin, CreatedAt, Department) '
                'VALUES(?, ?, ?, ?, ?, ?, ?)',
                (username, pwd_hash, salt, full_name, 1 if is_admin else 0, datetime.now().strftime('%Y-%m-%d %H:%M:%S'), department)
            )
            return User(cur.lastrowid, username, full_name, is_admin, department)

    def update_user_profile(self, user_id: int, full_name: str, department: str):
        full_name = (full_name or '').strip()
        department = (department or '').strip()
        if not full_name:
            raise ValueError('full_name required')
        with self.connect() as con:
            con.execute('UPDATE Users SET FullName=?, Department=? WHERE Id=?', (full_name, department, user_id))

    def create_first_admin(self, username: str, password: str, full_name: str) -> User:
        """Assign patients from databases predating accounts to the first admin."""
        user = self.create_user(username, password, full_name, is_admin=True)
        with self.connect() as con:
            con.execute('UPDATE Patients SET OwnerId=? WHERE OwnerId IS NULL', (user.id,))
        return user

    def verify_login(self, username: str, password: str) -> User | None:
        username = (username or '').strip()
        with self.connect() as con:
            row = con.execute(
                'SELECT Id, Username, FullName, IsAdmin, Department, PasswordHash, PasswordSalt FROM Users WHERE Username=?',
                (username,)
            ).fetchone()
        if not row:
            return None
        if not verify_password(password or '', row['PasswordHash'], row['PasswordSalt']):
            return None
        return self._user_from_row(row)

    def set_user_password(self, user_id: int, new_password: str):
        pwd_hash, salt = hash_password(new_password)
        with self.connect() as con:
            con.execute('UPDATE Users SET PasswordHash=?, PasswordSalt=? WHERE Id=?', (pwd_hash, salt, user_id))

    def delete_user(self, user_id: int):
        with self.connect() as con:
            con.execute('DELETE FROM Users WHERE Id=?', (user_id,))

    def get_department_head(self, department: str) -> str:
        if not department:
            return ''
        with self.connect() as con:
            row = con.execute('SELECT HeadName FROM DepartmentHeads WHERE Department=?', (department,)).fetchone()
        return row['HeadName'] if row else ''

    def set_department_head(self, department: str, head_name: str):
        head_name = (head_name or '').strip()
        with self.connect() as con:
            con.execute(
                'INSERT INTO DepartmentHeads(Department, HeadName) VALUES(?, ?) '
                'ON CONFLICT(Department) DO UPDATE SET HeadName=excluded.HeadName',
                (department, head_name)
            )

    def list_departments(self) -> list[str]:
        with self.connect() as con:
            rows = con.execute(
                'SELECT Department FROM Users '
                'UNION SELECT Department FROM Entries '
                'UNION SELECT Department FROM DepartmentHeads'
            )
            stored = {row['Department'] for row in rows if row['Department']}
        return sorted(stored.union(DEPARTMENTS))

    def list_department_heads(self) -> list[tuple[str, str]]:
        with self.connect() as con:
            rows = {r['Department']: r['HeadName'] for r in con.execute('SELECT Department, HeadName FROM DepartmentHeads').fetchall()}
        return [(department, rows.get(department, '')) for department in self.list_departments()]

    def get_patients(self, owner_id: int, filter_text: str = ''):
        filter_text = (filter_text or '').strip().lower()
        with self.connect() as con:
            rows = con.execute(
                'SELECT Id, FullName, BirthDate FROM Patients WHERE OwnerId=? ORDER BY FullName', (owner_id,)
            ).fetchall()
        result = []
        for r in rows:
            p = Patient(r['Id'], r['FullName'], parse_date_flexible(r['BirthDate']))
            if not filter_text or filter_text in p.full_name.lower():
                result.append(p)
        return result

    def upsert_patient(self, owner_id: int, full_name: str, birth_date: date):
        full_name = (full_name or '').strip()
        if not full_name:
            raise ValueError('full_name')
        birth_str = birth_date.strftime('%Y-%m-%d')
        with self.connect() as con:
            row = con.execute(
                'SELECT Id FROM Patients WHERE OwnerId = ? AND FullName = ? AND BirthDate = ? LIMIT 1',
                (owner_id, full_name, birth_str)
            ).fetchone()
            if row:
                return row['Id']
            cur = con.execute(
                'INSERT INTO Patients(FullName, BirthDate, OwnerId) VALUES(?, ?, ?)',
                (full_name, birth_str, owner_id)
            )
            return cur.lastrowid

    def delete_patient(self, owner_id: int, patient_id: int):
        with self.connect() as con:
            con.execute(
                'DELETE FROM Entries WHERE PatientId IN (SELECT Id FROM Patients WHERE Id = ? AND OwnerId = ?)',
                (patient_id, owner_id)
            )
            con.execute('DELETE FROM Patients WHERE Id = ? AND OwnerId = ?', (patient_id, owner_id))

    def get_entry_list_items(self, patient_id: int):
        with self.connect() as con:
            rows = con.execute(
                'SELECT Id, VisitDateTime FROM Entries WHERE PatientId=? ORDER BY datetime(VisitDateTime) DESC',
                (patient_id,)
            ).fetchall()
        return [(r['Id'], parse_datetime_flexible(r['VisitDateTime'])) for r in rows]

    def get_entry(self, entry_id: int):
        with self.connect() as con:
            row = con.execute('''
                SELECT Id, PatientId, VisitDateTime, Department, HistoryNo, Doctor,
                       Pulse, BpSys, BpDia, Rr, SpO2, Temperature, Complaints, Objective, Notes,
                       FinalDiagnosis, IsJointExam, IsEpicrisis
                FROM Entries WHERE Id=? LIMIT 1
            ''', (entry_id,)).fetchone()
        if not row:
            return None
        return DiaryEntry(
            id=row['Id'],
            patient_id=row['PatientId'],
            visit_datetime=parse_datetime_flexible(row['VisitDateTime']),
            department=row['Department'] or '',
            history_no=row['HistoryNo'] or '',
            doctor=row['Doctor'] or '',
            pulse=row['Pulse'],
            bp_sys=row['BpSys'],
            bp_dia=row['BpDia'],
            rr=row['Rr'],
            spo2=row['SpO2'],
            temperature=row['Temperature'],
            complaints=row['Complaints'] or '',
            objective=row['Objective'] or '',
            notes=row['Notes'] or '',
            final_diagnosis=row['FinalDiagnosis'] or '',
            is_joint_exam=bool(row['IsJointExam']),
            is_epicrisis=bool(row['IsEpicrisis'])
        )

    def create_entry(self, patient_id: int, dt: datetime):
        with self.connect() as con:
            cur = con.execute(
                'INSERT INTO Entries(PatientId, VisitDateTime) VALUES(?, ?)',
                (patient_id, dt.strftime('%Y-%m-%d %H:%M:%S'))
            )
            return cur.lastrowid

    def has_entry_on_date(self, patient_id: int, d: date):
        d0 = datetime.combine(d, datetime.min.time())
        d1 = d0 + timedelta(days=1)
        with self.connect() as con:
            row = con.execute('''
                SELECT COUNT(1) AS Cnt FROM Entries
                WHERE PatientId=?
                  AND datetime(VisitDateTime) >= datetime(?)
                  AND datetime(VisitDateTime) < datetime(?)
            ''', (patient_id, d0.strftime('%Y-%m-%d %H:%M:%S'), d1.strftime('%Y-%m-%d %H:%M:%S'))).fetchone()
            return row['Cnt'] > 0

    def get_last_entry(self, patient_id: int):
        with self.connect() as con:
            row = con.execute('''
                SELECT Id FROM Entries WHERE PatientId=?
                ORDER BY datetime(VisitDateTime) DESC LIMIT 1
            ''', (patient_id,)).fetchone()
        return self.get_entry(row['Id']) if row else None

    def update_entry(self, e: DiaryEntry):
        with self.connect() as con:
            con.execute('''
                UPDATE Entries SET
                    VisitDateTime=?, Department=?, HistoryNo=?, Doctor=?, Pulse=?,
                    BpSys=?, BpDia=?, Rr=?, SpO2=?, Temperature=?, Complaints=?, Objective=?, Notes=?,
                    FinalDiagnosis=?, IsJointExam=?, IsEpicrisis=?
                WHERE Id=?
            ''', (
                e.visit_datetime.strftime('%Y-%m-%d %H:%M:%S'),
                e.department,
                e.history_no,
                e.doctor,
                e.pulse,
                e.bp_sys,
                e.bp_dia,
                e.rr,
                e.spo2,
                e.temperature,
                e.complaints,
                e.objective,
                e.notes,
                e.final_diagnosis,
                1 if e.is_joint_exam else 0,
                1 if e.is_epicrisis else 0,
                e.id,
            ))

    def delete_entry(self, entry_id: int):
        with self.connect() as con:
            con.execute('DELETE FROM Entries WHERE Id=?', (entry_id,))

    def get_entries_asc(self, patient_id: int):
        with self.connect() as con:
            rows = con.execute('SELECT Id FROM Entries WHERE PatientId=? ORDER BY datetime(VisitDateTime) ASC', (patient_id,)).fetchall()
        return [self.get_entry(r['Id']) for r in rows]


class PopupGridDialog(tk.Toplevel):
    def __init__(self, master, title, values, current_value=None, columns=4, width=420, height=300):
        super().__init__(master)
        self.title(title)
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.result = None
        self.configure(bg='#eef3f9')

        outer = ttk.Frame(self, padding=12)
        outer.pack(fill='both', expand=True)

        title_lbl = tk.Label(outer, text=title, bg='#eef3f9', fg='#111a2b', font=('Segoe UI', 11, 'bold'))
        title_lbl.grid(row=0, column=0, sticky='w', pady=(0, 8))

        canvas = tk.Canvas(outer, width=width, height=height, highlightthickness=0, bg='#eef3f9')
        sb = ttk.Scrollbar(outer, orient='vertical', command=canvas.yview)
        frame = ttk.Frame(canvas)
        frame.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.create_window((0, 0), window=frame, anchor='nw')
        canvas.configure(yscrollcommand=sb.set)
        canvas.grid(row=1, column=0, sticky='nsew')
        sb.grid(row=1, column=1, sticky='ns')
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)

        for i, val in enumerate(values):
            r, c = divmod(i, columns)
            is_current = val == current_value
            btn = tk.Button(
                frame,
                text=str(val),
                width=10,
                relief='flat',
                bd=0,
                font=('Segoe UI', 10, 'bold' if is_current else 'normal'),
                bg='#dce8ff' if is_current else '#ffffff',
                fg='#111a2b',
                activebackground='#dce8ff',
                activeforeground='#111a2b',
                padx=8,
                pady=6,
                command=lambda v=val: self._choose(v),
                cursor='hand2'
            )
            btn.grid(row=r, column=c, padx=5, pady=5, sticky='ew')

        btns = ttk.Frame(outer)
        btns.grid(row=2, column=0, columnspan=2, sticky='e', pady=(10, 0))
        ttk.Button(btns, text='Отмена', command=self.destroy).pack(side='right')

    def _choose(self, value):
        self.result = value
        self.destroy()


class YearPickerDialog(tk.Toplevel):
    def __init__(self, master, selected_year: int):
        super().__init__(master)
        self.title('Выбор года')
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.result = None
        self.selected_year = selected_year
        self.start_year = selected_year - (selected_year % 12)
        self.configure(bg='#eef3f9')

        wrap = ttk.Frame(self, padding=12)
        wrap.pack(fill='both', expand=True)

        top = ttk.Frame(wrap)
        top.pack(fill='x', pady=(0, 8))
        ttk.Button(top, text='◀', width=3, command=lambda: self._shift(-12)).pack(side='left')
        self.lbl_range = tk.Label(top, text='', bg='#eef3f9', fg='#111a2b', font=('Segoe UI', 11, 'bold'))
        self.lbl_range.pack(side='left', expand=True)
        ttk.Button(top, text='▶', width=3, command=lambda: self._shift(12)).pack(side='right')

        self.grid_frame = ttk.Frame(wrap)
        self.grid_frame.pack()
        self._render()

        btns = ttk.Frame(wrap)
        btns.pack(fill='x', pady=(10, 0))
        ttk.Button(btns, text='Текущий год', command=lambda: self._choose(date.today().year)).pack(side='left')
        ttk.Button(btns, text='Отмена', command=self.destroy).pack(side='right')

    def _shift(self, delta):
        self.start_year += delta
        self._render()

    def _render(self):
        for child in self.grid_frame.winfo_children():
            child.destroy()
        years = list(range(self.start_year, self.start_year + 12))
        self.lbl_range.config(text=f'{years[0]}–{years[-1]}')
        for i, yr in enumerate(years):
            r, c = divmod(i, 4)
            is_selected = yr == self.selected_year
            btn = tk.Button(
                self.grid_frame,
                text=str(yr),
                width=8,
                relief='flat',
                bd=0,
                font=('Segoe UI', 10, 'bold' if is_selected else 'normal'),
                bg='#dce8ff' if is_selected else '#ffffff',
                fg='#111a2b',
                activebackground='#dce8ff',
                activeforeground='#111a2b',
                padx=8,
                pady=8,
                command=lambda y=yr: self._choose(y),
                cursor='hand2'
            )
            btn.grid(row=r, column=c, padx=5, pady=5, sticky='ew')

    def _choose(self, year: int):
        self.result = year
        self.destroy()


class SmartCalendar(ttk.Frame):
    MONTHS_RU = ['Январь', 'Февраль', 'Март', 'Апрель', 'Май', 'Июнь', 'Июль', 'Август', 'Сентябрь', 'Октябрь', 'Ноябрь', 'Декабрь']
    WEEKDAYS_RU = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']

    def __init__(self, master, initial_date=None, on_select=None, multi_select=False):
        super().__init__(master)
        initial_date = initial_date or date.today()
        self.display_year = initial_date.year
        self.display_month = initial_date.month
        self.multi_select = multi_select
        self.selected_date = initial_date
        self.selected_dates = set()
        self.on_select = on_select
        self._day_buttons = []
        self.configure(style='TFrame')
        self._build()
        self._refresh()

    def _build(self):
        card = tk.Frame(self, bg='#ffffff', bd=1, relief='solid', padx=10, pady=10)
        card.pack(fill='both', expand=True)

        header = tk.Frame(card, bg='#ffffff')
        header.pack(fill='x', pady=(0, 10))
        ttk.Button(header, text='◀', width=3, command=self.prev_month).pack(side='left')
        self.month_btn = tk.Button(header, text='', relief='flat', bd=0, bg='#eff5ff', fg='#1d4ed8', activebackground='#dce8ff', activeforeground='#1d4ed8', font=('Segoe UI', 10, 'bold'), padx=10, pady=6, cursor='hand2', command=self.pick_month)
        self.month_btn.pack(side='left', padx=6)
        self.year_btn = tk.Button(header, text='', relief='flat', bd=0, bg='#eff5ff', fg='#1d4ed8', activebackground='#dce8ff', activeforeground='#1d4ed8', font=('Segoe UI', 10, 'bold'), padx=10, pady=6, cursor='hand2', command=self.pick_year)
        self.year_btn.pack(side='left')
        ttk.Button(header, text='▶', width=3, command=self.next_month).pack(side='right')

        grid = tk.Frame(card, bg='#ffffff')
        grid.pack()
        for c, wd in enumerate(self.WEEKDAYS_RU):
            lbl = tk.Label(grid, text=wd, anchor='center', width=4, bg='#ffffff', fg='#7d8aa0', font=('Segoe UI', 9, 'bold'))
            lbl.grid(row=0, column=c, padx=2, pady=(0, 4))
        for r in range(6):
            row = []
            for c in range(7):
                b = tk.Button(grid, text='', width=4, relief='flat', bd=0, font=('Segoe UI', 10), cursor='hand2', command=lambda d=None: None)
                b.grid(row=r + 1, column=c, padx=2, pady=2, ipadx=3, ipady=5)
                row.append(b)
            self._day_buttons.append(row)

    def _refresh(self):
        self.month_btn.config(text=self.MONTHS_RU[self.display_month - 1])
        self.year_btn.config(text=str(self.display_year))
        cal = pycalendar.Calendar(firstweekday=0)
        weeks = cal.monthdayscalendar(self.display_year, self.display_month)
        while len(weeks) < 6:
            weeks.append([0] * 7)

        for r, week in enumerate(weeks):
            for c, day_num in enumerate(week):
                btn = self._day_buttons[r][c]
                if day_num == 0:
                    btn.config(text='', state='disabled', bg='#f6f9fc', fg='#c3cddb', activebackground='#f6f9fc', command=lambda: None)
                else:
                    cur = date(self.display_year, self.display_month, day_num)
                    bg = '#ffffff'
                    fg = '#111a2b'
                    if c >= 5:
                        fg = '#7d8aa0'
                    if cur == date.today():
                        bg = '#e6f6f1'
                        fg = '#0f8b6c'
                    if self._is_selected(cur):
                        bg = '#2563eb'
                        fg = '#ffffff'
                    btn.config(text=str(day_num), state='normal', bg=bg, fg=fg, activebackground='#93c5fd', activeforeground='#111a2b', command=lambda d=cur: self.select_date(d))

    def _is_selected(self, d):
        if self.multi_select:
            return d in self.selected_dates
        return d == self.selected_date

    def select_date(self, d):
        if self.multi_select:
            if d in self.selected_dates:
                self.selected_dates.discard(d)
            else:
                self.selected_dates.add(d)
        self.selected_date = d
        self.display_year = d.year
        self.display_month = d.month
        self._refresh()
        if self.on_select:
            self.on_select(d)

    def clear_dates(self):
        self.selected_dates.clear()
        self._refresh()

    def get_dates(self):
        return sorted(self.selected_dates)

    def prev_month(self):
        if self.display_month == 1:
            self.display_month = 12
            self.display_year -= 1
        else:
            self.display_month -= 1
        self._refresh()

    def next_month(self):
        if self.display_month == 12:
            self.display_month = 1
            self.display_year += 1
        else:
            self.display_month += 1
        self._refresh()

    def pick_month(self):
        dlg = PopupGridDialog(self, 'Выбор месяца', self.MONTHS_RU, self.MONTHS_RU[self.display_month - 1], columns=3, width=360, height=180)
        self.wait_window(dlg)
        if dlg.result:
            self.display_month = self.MONTHS_RU.index(dlg.result) + 1
            last_day = pycalendar.monthrange(self.display_year, self.display_month)[1]
            day = min(self.selected_date.day, last_day)
            self.selected_date = date(self.display_year, self.display_month, day)
            self._refresh()

    def pick_year(self):
        dlg = YearPickerDialog(self, self.display_year)
        self.wait_window(dlg)
        if dlg.result:
            self.display_year = int(dlg.result)
            last_day = pycalendar.monthrange(self.display_year, self.display_month)[1]
            day = min(self.selected_date.day, last_day)
            self.selected_date = date(self.display_year, self.display_month, day)
            self._refresh()

    def get_date(self):
        return self.selected_date


class CalendarDialog(tk.Toplevel):
    def __init__(self, master, title='Выбор даты', initial_date=None):
        super().__init__(master)
        self.title(title)
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.result_date = None
        self.configure(bg='#eef3f9')

        outer = FlatPanel(self, padding=12)
        outer.pack(fill='both', expand=True, padx=12, pady=12)
        frm = outer.body
        self.cal = SmartCalendar(frm, initial_date=initial_date or date.today())
        self.cal.pack()

        btns = ttk.Frame(frm, style='Card.TFrame')
        btns.pack(fill='x', pady=(10, 0))
        ttk.Button(btns, text='Сегодня', command=lambda: self.cal.select_date(date.today())).pack(side='left')
        ttk.Button(btns, text='OK', command=self.on_ok, style='FlatPrimary.TButton').pack(side='right')
        ttk.Button(btns, text='Отмена', command=self.destroy).pack(side='right', padx=(0, 6))

    def on_ok(self):
        self.result_date = self.cal.get_date()
        self.destroy()


class MultiDatePickerDialog(tk.Toplevel):
    def __init__(self, master, title='Выбор дат', initial_date=None):
        super().__init__(master)
        self.title(title)
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.result_dates = []
        self.configure(bg='#eef3f9')

        outer = FlatPanel(self, padding=12)
        outer.pack(fill='both', expand=True, padx=12, pady=12)
        frm = outer.body

        tk.Label(
            frm, text='Кликните по одной или нескольким датам. Повторный клик снимает выбор.',
            bg='white', fg='#111a2b', font=('Segoe UI', 10, 'bold'), wraplength=320, justify='left'
        ).pack(anchor='w', pady=(0, 8))

        self.cal = SmartCalendar(frm, initial_date=initial_date or date.today(), multi_select=True, on_select=self._on_select)
        self.cal.pack()

        self.count_lbl = ttk.Label(frm, text='', style='Card.TLabel')
        self.count_lbl.pack(anchor='w', pady=(8, 0))
        self._update_count()

        btns = ttk.Frame(frm, style='Card.TFrame')
        btns.pack(fill='x', pady=(10, 0))
        ttk.Button(btns, text='Сегодня', command=lambda: self.cal.select_date(date.today())).pack(side='left')
        ttk.Button(btns, text='Очистить', command=self._clear).pack(side='left', padx=(6, 0))
        ttk.Button(btns, text='OK', command=self.on_ok, style='FlatPrimary.TButton').pack(side='right')
        ttk.Button(btns, text='Отмена', command=self.destroy).pack(side='right', padx=(0, 6))

    def _on_select(self, _d):
        self._update_count()

    def _update_count(self):
        n = len(self.cal.selected_dates)
        self.count_lbl.config(text=f'Выбрано дат: {n}')

    def _clear(self):
        self.cal.clear_dates()
        self._update_count()

    def on_ok(self):
        self.result_dates = self.cal.get_dates()
        self.destroy()


class Exporters:
    @staticmethod
    def entry_heading(e: DiaryEntry, default: str = 'Осмотр лечащего врача') -> str:
        if e.is_joint_exam and e.is_epicrisis:
            return 'СОВМЕСТНЫЙ ОСМОТР С НАЧАЛЬНИКОМ ОТДЕЛЕНИЯ – ЭТАПНЫЙ ЭПИКРИЗ'
        if e.is_joint_exam:
            return 'Совместный осмотр начальника отделения и лечащего врача'
        if e.is_epicrisis:
            return 'ЭТАПНЫЙ ЭПИКРИЗ'
        return default

    @staticmethod
    def signature_lines(e: DiaryEntry, head_name: str = ''):
        if e.is_joint_exam:
            return [('НАЧАЛЬНИК ОТДЕЛЕНИЯ', head_name), ('ЛЕЧАЩИЙ ВРАЧ', e.doctor)]
        return [('ЛЕЧАЩИЙ ВРАЧ', e.doctor)]

    @staticmethod
    def vitals_text(e: DiaryEntry):
        pulse = '' if e.pulse is None else str(e.pulse)
        bp = '' if e.bp_sys is None or e.bp_dia is None else f'{e.bp_sys}/{e.bp_dia}'
        rr = '' if e.rr is None else str(e.rr)
        spo2 = '' if e.spo2 is None else str(e.spo2)
        temp = '' if e.temperature is None else f'{e.temperature:.1f}'
        return f'Пульс: {pulse}    АД: {bp}    ЧД: {rr}    SpO2: {spo2}    t°: {temp}'

    @staticmethod
    def export_docx(patient: Patient, entries, out_path: str, head_lookup=lambda department: ''):
        from docx import Document
        from docx.shared import Pt
        from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        def set_run_font(run, bold=False, underline=False):
            run.font.name = 'Times New Roman'
            run._element.rPr.rFonts.set(qn('w:eastAsia'), 'Times New Roman')
            run.font.size = Pt(11)
            run.bold = bold
            run.underline = underline

        def format_paragraph(p, align=WD_ALIGN_PARAGRAPH.LEFT, first_line=False, keep_next=False):
            p.alignment = align
            pf = p.paragraph_format
            pf.space_before = Pt(0)
            pf.space_after = Pt(0)
            pf.line_spacing = 1
            pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
            if first_line:
                pf.first_line_indent = Pt(35.4)
            pPr = p._p.get_or_add_pPr()
            keep_lines = OxmlElement('w:keepLines')
            pPr.append(keep_lines)
            if keep_next:
                keep_next_el = OxmlElement('w:keepNext')
                pPr.append(keep_next_el)

        doc = Document()
        sec = doc.sections[0]
        sec.top_margin = Pt(42)
        sec.bottom_margin = Pt(42)
        sec.left_margin = Pt(56)
        sec.right_margin = Pt(28)
        style = doc.styles['Normal']
        style.font.name = 'Times New Roman'
        style._element.rPr.rFonts.set(qn('w:eastAsia'), 'Times New Roman')
        style.font.size = Pt(11)

        for e in entries:
            p = doc.add_paragraph()
            format_paragraph(p, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
            r = p.add_run(Exporters.entry_heading(e))
            set_run_font(r, bold=True)

            p = doc.add_paragraph()
            format_paragraph(p, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
            r = p.add_run(f'{patient.full_name}, {patient.birth_date:%d.%m.%Y}')
            set_run_font(r, bold=True, underline=True)

            p = doc.add_paragraph()
            format_paragraph(p, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
            r = p.add_run(f'Осмотрен: {e.visit_datetime:%d.%m.%Y} в {e.visit_datetime:%H:%M}')
            set_run_font(r)

            dep = (e.department or '').strip()
            hist = (e.history_no or '').strip()
            dep_hist = ''
            if dep and hist:
                dep_hist = f'{dep}    История болезни: {hist}'
            elif dep:
                dep_hist = dep
            elif hist:
                dep_hist = f'История болезни: {hist}'
            if dep_hist:
                p = doc.add_paragraph()
                format_paragraph(p, align=WD_ALIGN_PARAGRAPH.CENTER, keep_next=True)
                r = p.add_run(dep_hist)
                set_run_font(r)

            p = doc.add_paragraph()
            format_paragraph(p, keep_next=True)
            r = p.add_run('Жалобы: ')
            set_run_font(r, bold=True)
            r = p.add_run(e.complaints or '')
            set_run_font(r)

            p = doc.add_paragraph()
            format_paragraph(p, align=WD_ALIGN_PARAGRAPH.JUSTIFY, keep_next=True)
            r = p.add_run('Данные объективного обследования: ')
            set_run_font(r, bold=True)
            r = p.add_run(e.objective or '')
            set_run_font(r)

            if (e.final_diagnosis or '').strip():
                p = doc.add_paragraph()
                format_paragraph(p, align=WD_ALIGN_PARAGRAPH.JUSTIFY, keep_next=True)
                r = p.add_run('Окончательный диагноз: ')
                set_run_font(r, bold=True)
                r = p.add_run(e.final_diagnosis.strip())
                set_run_font(r)

            p = doc.add_paragraph()
            format_paragraph(p, keep_next=True)
            r = p.add_run(Exporters.vitals_text(e))
            set_run_font(r)

            p = doc.add_paragraph()
            format_paragraph(p, align=WD_ALIGN_PARAGRAPH.JUSTIFY, keep_next=True)
            r = p.add_run('Примечания: ')
            set_run_font(r, bold=True)
            r = p.add_run(e.notes or '')
            set_run_font(r)

            sig_lines = Exporters.signature_lines(e, head_lookup(e.department))
            for idx, (role, name) in enumerate(sig_lines):
                p = doc.add_paragraph()
                is_last = idx == len(sig_lines) - 1
                format_paragraph(p, align=WD_ALIGN_PARAGRAPH.RIGHT, keep_next=True)
                r = p.add_run(role)
                set_run_font(r)

                p = doc.add_paragraph()
                format_paragraph(p, align=WD_ALIGN_PARAGRAPH.RIGHT, keep_next=not is_last)
                r = p.add_run(name or '')
                set_run_font(r)
                if is_last:
                    p.paragraph_format.space_after = Pt(2)

        doc.save(out_path)

    @staticmethod
    def export_pdf(patient: Patient, entries, out_path: str, head_lookup=lambda department: ''):
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.enums import TA_CENTER, TA_RIGHT
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        from xml.sax.saxutils import escape as esc

        fonts = os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts')
        pdfmetrics.registerFont(TTFont('Arial', os.path.join(fonts, 'arial.ttf')))
        pdfmetrics.registerFont(TTFont('Arial-Bold', os.path.join(fonts, 'arialbd.ttf')))
        pdfmetrics.registerFontFamily('Arial', normal='Arial', bold='Arial-Bold')

        styles = getSampleStyleSheet()
        normal = styles['Normal']
        normal.fontName = 'Arial'
        normal.fontSize = 10
        normal.leading = 13
        center = ParagraphStyle('center', parent=normal, alignment=TA_CENTER, spaceAfter=8)
        right = ParagraphStyle('right', parent=normal, alignment=TA_RIGHT)

        story = []
        for e in entries:
            heading = Exporters.entry_heading(e, default='ДНЕВНИК')
            story.append(Paragraph(f'<b>{esc(heading)}</b><br/><b><u>{esc(patient.full_name)}, {patient.birth_date:%d.%m.%Y}</u></b>', center))
            story.append(Paragraph(f'Осмотрен: {e.visit_datetime:%d.%m.%Y} в {e.visit_datetime:%H:%M}', center))
            dep_hist = '    '.join([x for x in [e.department.strip(), f'История болезни: {e.history_no}'.strip() if e.history_no else ''] if x])
            if dep_hist:
                story.append(Paragraph(esc(dep_hist), center))
            story.append(Paragraph(f'<b>Жалобы:</b> {esc(e.complaints)}', normal))
            story.append(Paragraph(f'<b>Данные объективного обследования:</b> {esc(e.objective)}', normal))
            if (e.final_diagnosis or '').strip():
                story.append(Paragraph(f'<b>Окончательный диагноз:</b> {esc(e.final_diagnosis.strip())}', normal))
            story.append(Paragraph(esc(Exporters.vitals_text(e)), normal))
            story.append(Paragraph(f'<b>Примечания:</b> {esc(e.notes)}', normal))
            story.append(Spacer(1, 10))
            sig_html = '<br/>'.join(f'{esc(role)}<br/>{esc(name or "")}' for role, name in Exporters.signature_lines(e, head_lookup(e.department)))
            story.append(Paragraph(sig_html, right))
            story.append(Spacer(1, 18))

        SimpleDocTemplate(out_path, pagesize=A4, leftMargin=45, rightMargin=45, topMargin=35, bottomMargin=35).build(story)


class SetupAdminWindow(tk.Tk):
    def __init__(self, repo: Repository):
        super().__init__()
        self.repo = repo
        self.created_user: User | None = None
        self.title('МедКарта+ — Первоначальная настройка')
        self.geometry('440x420')
        self.resizable(False, False)
        self.configure(bg='#eef3f9')
        apply_window_icon(self)
        bind_clipboard_shortcuts(self)
        self._build_ui()
        self.protocol('WM_DELETE_WINDOW', self._cancel)

    def _build_ui(self):
        tk.Frame(self, bg='#2563eb', height=4).pack(fill='x')
        outer = FlatPanel(self, border='#c9d6e5', padding=(28, 24))
        outer.pack(fill='both', expand=True, padx=16, pady=16)
        card = outer.body

        tk.Label(card, text='МедКарта+', bg='white', fg='#111a2b', font=('Segoe UI', 18, 'bold')).pack(anchor='w')
        tk.Label(
            card, text='Создайте учётную запись администратора',
            bg='white', fg='#7d8aa0', font=('Segoe UI', 10), wraplength=380, justify='left'
        ).pack(anchor='w', pady=(0, 16))

        self.full_name_var = tk.StringVar()
        self.username_var = tk.StringVar()
        self.password_var = tk.StringVar()
        self.password2_var = tk.StringVar()

        for label, var, show in [
            ('ФИО администратора', self.full_name_var, None),
            ('Логин', self.username_var, None),
            ('Пароль', self.password_var, '•'),
            ('Повторите пароль', self.password2_var, '•'),
        ]:
            tk.Label(card, text=label, bg='white', fg='#111a2b', font=('Segoe UI', 10)).pack(anchor='w')
            kwargs = {'show': show} if show else {}
            tk.Entry(card, textvariable=var, font=('Segoe UI', 11), relief='solid', bd=1, bg=ENTRY_BG, **kwargs).pack(
                fill='x', pady=(2, 12)
            )

        self.error_lbl = tk.Label(card, text='', bg='white', fg='#dc2626', font=('Segoe UI', 9), wraplength=380, justify='left')
        self.error_lbl.pack(anchor='w', pady=(0, 10))

        btn = tk.Button(
            card, text='Создать администратора', command=self._submit, bg='#2563eb', fg='white',
            activebackground='#1d4ed8', activeforeground='white', relief='flat',
            font=('Segoe UI', 10, 'bold'), padx=12, pady=8, cursor='hand2'
        )
        btn.pack(fill='x')
        self.bind('<Return>', lambda _e: self._submit())

    def _submit(self):
        full_name = self.full_name_var.get().strip()
        username = self.username_var.get().strip()
        password = self.password_var.get()
        password2 = self.password2_var.get()
        if not full_name or not username or not password:
            self.error_lbl.config(text='Заполните все поля.')
            return
        if len(password) < 4:
            self.error_lbl.config(text='Пароль должен быть не короче 4 символов.')
            return
        if password != password2:
            self.error_lbl.config(text='Пароли не совпадают.')
            return
        try:
            self.created_user = self.repo.create_first_admin(username, password, full_name)
        except ValueError as ex:
            self.error_lbl.config(text=str(ex))
            return
        self.destroy()

    def _cancel(self):
        self.created_user = None
        self.destroy()


class LoginWindow(tk.Tk):
    def __init__(self, repo: Repository):
        super().__init__()
        self.repo = repo
        self.result_user: User | None = None
        self.title('МедКарта+ — Вход')
        self.geometry('380x320')
        self.resizable(False, False)
        self.configure(bg='#eef3f9')
        apply_window_icon(self)
        bind_clipboard_shortcuts(self)
        self._build_ui()
        self.protocol('WM_DELETE_WINDOW', self._cancel)

    def _build_ui(self):
        tk.Frame(self, bg='#2563eb', height=4).pack(fill='x')
        outer = FlatPanel(self, border='#c9d6e5', padding=(28, 24))
        outer.pack(fill='both', expand=True, padx=16, pady=16)
        card = outer.body

        tk.Label(card, text='МедКарта+', bg='white', fg='#111a2b', font=('Segoe UI', 18, 'bold')).pack(anchor='w')
        tk.Label(card, text='Вход в систему', bg='white', fg='#7d8aa0', font=('Segoe UI', 10)).pack(anchor='w', pady=(0, 16))

        tk.Label(card, text='Логин', bg='white', fg='#111a2b', font=('Segoe UI', 10)).pack(anchor='w')
        self.username_var = tk.StringVar()
        e_user = tk.Entry(card, textvariable=self.username_var, font=('Segoe UI', 11), relief='solid', bd=1, bg=ENTRY_BG)
        e_user.pack(fill='x', pady=(2, 12))

        tk.Label(card, text='Пароль', bg='white', fg='#111a2b', font=('Segoe UI', 10)).pack(anchor='w')
        self.password_var = tk.StringVar()
        e_pwd = tk.Entry(card, textvariable=self.password_var, show='•', font=('Segoe UI', 11), relief='solid', bd=1, bg=ENTRY_BG)
        e_pwd.pack(fill='x', pady=(2, 6))

        self.error_lbl = tk.Label(card, text='', bg='white', fg='#dc2626', font=('Segoe UI', 9))
        self.error_lbl.pack(anchor='w', pady=(0, 10))

        btn = tk.Button(
            card, text='Войти', command=self._submit, bg='#2563eb', fg='white',
            activebackground='#1d4ed8', activeforeground='white', relief='flat',
            font=('Segoe UI', 10, 'bold'), padx=12, pady=8, cursor='hand2'
        )
        btn.pack(fill='x')

        self.bind('<Return>', lambda _e: self._submit())
        e_user.focus_set()

    def _submit(self):
        username = self.username_var.get().strip()
        password = self.password_var.get()
        if not username or not password:
            self.error_lbl.config(text='Введите логин и пароль.')
            return
        user = self.repo.verify_login(username, password)
        if user is None:
            self.error_lbl.config(text='Неверный логин или пароль.')
            self.password_var.set('')
            return
        self.result_user = user
        self.destroy()

    def _cancel(self):
        self.result_user = None
        self.destroy()


class UserManagementDialog(tk.Toplevel):
    def __init__(self, master, repo: Repository, current_user: User):
        super().__init__(master)
        self.repo = repo
        self.current_user = current_user
        self.title('Пользователи')
        self.geometry('520x420')
        self.transient(master)
        self.grab_set()
        self.configure(bg='#eef3f9')
        self._build_ui()
        self._reload()

    def _build_ui(self):
        outer = FlatPanel(self, padding=12)
        outer.pack(fill='both', expand=True, padx=12, pady=12)
        frm = outer.body
        frm.rowconfigure(0, weight=1)
        frm.columnconfigure(0, weight=1)

        list_wrap = ttk.Frame(frm, style='Card.TFrame')
        list_wrap.grid(row=0, column=0, sticky='nsew')
        list_wrap.rowconfigure(0, weight=1)
        list_wrap.columnconfigure(0, weight=1)
        self.lst_users = tk.Listbox(list_wrap, font=('Segoe UI', 10), bd=1, relief='solid', activestyle='none')
        self.lst_users.grid(row=0, column=0, sticky='nsew')
        sb = ttk.Scrollbar(list_wrap, orient='vertical', command=self.lst_users.yview)
        self.lst_users.configure(yscrollcommand=sb.set)
        sb.grid(row=0, column=1, sticky='ns')

        btns = ttk.Frame(frm, style='Card.TFrame', padding=(0, 10, 0, 0))
        btns.grid(row=1, column=0, sticky='ew')
        ttk.Button(btns, text='Добавить врача', command=self._add_user).pack(side='left')
        ttk.Button(btns, text='Редактировать', command=self._edit_user).pack(side='left', padx=(8, 0))
        ttk.Button(btns, text='Сбросить пароль', command=self._reset_password).pack(side='left', padx=(8, 0))
        ttk.Button(btns, text='Удалить', command=self._delete_user, style='FlatDanger.TButton').pack(side='left', padx=(8, 0))
        ttk.Button(btns, text='Закрыть', command=self.destroy).pack(side='right')

    def _reload(self):
        self.users = self.repo.list_users()
        self.lst_users.delete(0, tk.END)
        for u in self.users:
            role = 'администратор' if u.is_admin else 'врач'
            dept = f', {u.department}' if u.department else ''
            self.lst_users.insert(tk.END, f'{u.full_name}  ({u.username}, {role}{dept})')

    def _selected_user(self) -> User | None:
        sel = self.lst_users.curselection()
        if not sel:
            return None
        return self.users[sel[0]]

    def _add_user(self):
        dlg = _UserFormDialog(self, title='Новый врач')
        self.wait_window(dlg)
        if not dlg.result:
            return
        full_name, username, password, is_admin, department = dlg.result
        try:
            self.repo.create_user(username, password, full_name, is_admin, department)
        except ValueError as ex:
            messagebox.showerror('Ошибка', str(ex), parent=self)
            return
        self._reload()

    def _edit_user(self):
        user = self._selected_user()
        if not user:
            messagebox.showinfo('Информация', 'Выберите пользователя из списка.', parent=self)
            return
        dlg = _UserEditDialog(self, user)
        self.wait_window(dlg)
        if not dlg.result:
            return
        full_name, department = dlg.result
        self.repo.update_user_profile(user.id, full_name, department)
        self._reload()

    def _reset_password(self):
        user = self._selected_user()
        if not user:
            messagebox.showinfo('Информация', 'Выберите пользователя из списка.', parent=self)
            return
        dlg = _PasswordFormDialog(self, title=f'Новый пароль для «{user.full_name}»')
        self.wait_window(dlg)
        if dlg.result:
            self.repo.set_user_password(user.id, dlg.result)
            messagebox.showinfo('Готово', 'Пароль обновлён.', parent=self)

    def _delete_user(self):
        user = self._selected_user()
        if not user:
            messagebox.showinfo('Информация', 'Выберите пользователя из списка.', parent=self)
            return
        if user.id == self.current_user.id:
            messagebox.showwarning('Внимание', 'Нельзя удалить свою же учётную запись, пока вы вошли под ней.', parent=self)
            return
        if user.is_admin and self.repo.count_admins() <= 1:
            messagebox.showwarning('Внимание', 'Нельзя удалить последнего администратора.', parent=self)
            return
        if not messagebox.askyesno(
            'Подтверждение',
            f'Удалить учётную запись «{user.full_name}»? Пациенты этого врача останутся в базе, но станут недоступны для входа.',
            parent=self
        ):
            return
        self.repo.delete_user(user.id)
        self._reload()


class _UserFormDialog(tk.Toplevel):
    def __init__(self, master, title: str):
        super().__init__(master)
        self.title(title)
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.result = None
        self.configure(bg='#eef3f9')

        outer = FlatPanel(self, padding=14)
        outer.pack(fill='both', expand=True, padx=12, pady=12)
        frm = outer.body

        self.full_name_var = tk.StringVar()
        self.username_var = tk.StringVar()
        self.password_var = tk.StringVar()
        self.is_admin_var = tk.BooleanVar(value=False)
        self.department_var = tk.StringVar()

        for r, (label, var) in enumerate([
            ('ФИО', self.full_name_var), ('Логин', self.username_var), ('Пароль', self.password_var)
        ]):
            ttk.Label(frm, text=label, style='Card.TLabel').grid(row=r, column=0, sticky='w', pady=(0, 6))
            show = '•' if var is self.password_var else ''
            ttk.Entry(frm, textvariable=var, show=show, width=28).grid(row=r, column=1, sticky='ew', pady=(0, 6), padx=(8, 0))

        ttk.Label(frm, text='Отделение', style='Card.TLabel').grid(row=3, column=0, sticky='w', pady=(0, 6))
        ttk.Combobox(frm, textvariable=self.department_var, values=DEPARTMENTS, width=26).grid(
            row=3, column=1, sticky='ew', pady=(0, 6), padx=(8, 0)
        )

        ttk.Checkbutton(frm, text='Администратор', variable=self.is_admin_var, style='Card.TCheckbutton').grid(row=4, column=0, columnspan=2, sticky='w', pady=(4, 10))

        btns = ttk.Frame(frm, style='Card.TFrame')
        btns.grid(row=5, column=0, columnspan=2, sticky='e')
        ttk.Button(btns, text='Создать', command=self._ok, style='FlatPrimary.TButton').pack(side='right')
        ttk.Button(btns, text='Отмена', command=self.destroy).pack(side='right', padx=(0, 6))

    def _ok(self):
        full_name = self.full_name_var.get().strip()
        username = self.username_var.get().strip()
        password = self.password_var.get()
        if not full_name or not username or not password:
            messagebox.showwarning('Внимание', 'Заполните все поля.', parent=self)
            return
        if len(password) < 4:
            messagebox.showwarning('Внимание', 'Пароль должен быть не короче 4 символов.', parent=self)
            return
        self.result = (full_name, username, password, self.is_admin_var.get(), self.department_var.get().strip())
        self.destroy()


class _UserEditDialog(tk.Toplevel):
    def __init__(self, master, user: User):
        super().__init__(master)
        self.title(f'Редактирование — {user.full_name}')
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.result = None
        self.configure(bg='#eef3f9')

        outer = FlatPanel(self, padding=14)
        outer.pack(fill='both', expand=True, padx=12, pady=12)
        frm = outer.body

        self.full_name_var = tk.StringVar(value=user.full_name)
        self.department_var = tk.StringVar(value=user.department)

        ttk.Label(frm, text='ФИО', style='Card.TLabel').grid(row=0, column=0, sticky='w', pady=(0, 6))
        ttk.Entry(frm, textvariable=self.full_name_var, width=28).grid(row=0, column=1, sticky='ew', pady=(0, 6), padx=(8, 0))

        ttk.Label(frm, text='Отделение', style='Card.TLabel').grid(row=1, column=0, sticky='w', pady=(0, 6))
        ttk.Combobox(frm, textvariable=self.department_var, values=DEPARTMENTS, width=26).grid(
            row=1, column=1, sticky='ew', pady=(0, 6), padx=(8, 0)
        )

        btns = ttk.Frame(frm, style='Card.TFrame')
        btns.grid(row=2, column=0, columnspan=2, sticky='e', pady=(8, 0))
        ttk.Button(btns, text='Сохранить', command=self._ok, style='FlatPrimary.TButton').pack(side='right')
        ttk.Button(btns, text='Отмена', command=self.destroy).pack(side='right', padx=(0, 6))

    def _ok(self):
        full_name = self.full_name_var.get().strip()
        if not full_name:
            messagebox.showwarning('Внимание', 'Укажите ФИО.', parent=self)
            return
        self.result = (full_name, self.department_var.get().strip())
        self.destroy()


class _PasswordFormDialog(tk.Toplevel):
    def __init__(self, master, title: str):
        super().__init__(master)
        self.title(title)
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.result = None
        self.configure(bg='#eef3f9')

        outer = FlatPanel(self, padding=14)
        outer.pack(fill='both', expand=True, padx=12, pady=12)
        frm = outer.body
        ttk.Label(frm, text='Новый пароль', style='Card.TLabel').grid(row=0, column=0, sticky='w', pady=(0, 6))
        self.password_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.password_var, show='•', width=28).grid(row=0, column=1, sticky='ew', padx=(8, 0))

        btns = ttk.Frame(frm, style='Card.TFrame', padding=(0, 12, 0, 0))
        btns.grid(row=1, column=0, columnspan=2, sticky='e')
        ttk.Button(btns, text='Сохранить', command=self._ok, style='FlatPrimary.TButton').pack(side='right')
        ttk.Button(btns, text='Отмена', command=self.destroy).pack(side='right', padx=(0, 6))

    def _ok(self):
        password = self.password_var.get()
        if len(password) < 4:
            messagebox.showwarning('Внимание', 'Пароль должен быть не короче 4 символов.', parent=self)
            return
        self.result = password
        self.destroy()


class DepartmentHeadsDialog(tk.Toplevel):
    def __init__(self, master, repo: Repository):
        super().__init__(master)
        self.repo = repo
        self.title('Отделения')
        self.geometry('560x440')
        self.transient(master)
        self.grab_set()
        self.configure(bg='#eef3f9')
        self._build_ui()
        self._reload()

    def _build_ui(self):
        outer = FlatPanel(self, padding=12)
        outer.pack(fill='both', expand=True, padx=12, pady=12)
        frm = outer.body
        frm.rowconfigure(0, weight=1)
        frm.columnconfigure(0, weight=1)

        list_wrap = ttk.Frame(frm, style='Card.TFrame')
        list_wrap.grid(row=0, column=0, sticky='nsew')
        list_wrap.rowconfigure(0, weight=1)
        list_wrap.columnconfigure(0, weight=1)
        self.lst_depts = tk.Listbox(list_wrap, font=('Segoe UI', 10), bd=0, relief='flat', activestyle='none')
        self.lst_depts.grid(row=0, column=0, sticky='nsew')
        sb = ttk.Scrollbar(list_wrap, orient='vertical', command=self.lst_depts.yview)
        self.lst_depts.configure(yscrollcommand=sb.set)
        sb.grid(row=0, column=1, sticky='ns')

        btns = ttk.Frame(frm, style='Card.TFrame', padding=(0, 10, 0, 0))
        btns.grid(row=1, column=0, sticky='ew')
        ttk.Button(btns, text='Указать начальника', command=self._edit_head).pack(side='left')
        ttk.Button(btns, text='Закрыть', command=self.destroy).pack(side='right')

    def _reload(self):
        self.heads = self.repo.list_department_heads()
        self.lst_depts.delete(0, tk.END)
        for department, head_name in self.heads:
            label = head_name if head_name else 'не назначен'
            self.lst_depts.insert(tk.END, f'{department} — {label}')

    def _selected_department(self):
        sel = self.lst_depts.curselection()
        if not sel:
            return None
        return self.heads[sel[0]]

    def _edit_head(self):
        selected = self._selected_department()
        if not selected:
            messagebox.showinfo('Информация', 'Выберите отделение из списка.', parent=self)
            return
        department, head_name = selected
        dlg = _DepartmentHeadFormDialog(self, department, head_name)
        self.wait_window(dlg)
        if dlg.result is None:
            return
        self.repo.set_department_head(department, dlg.result)
        self._reload()


class _DepartmentHeadFormDialog(tk.Toplevel):
    def __init__(self, master, department: str, head_name: str):
        super().__init__(master)
        self.title('Начальник отделения')
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.result = None

        outer = FlatPanel(self, padding=14)
        outer.pack(fill='both', expand=True, padx=12, pady=12)
        frm = outer.body

        ttk.Label(frm, text=department, style='Card.TLabel', font=('Segoe UI', 10, 'bold'), wraplength=320, justify='left').grid(
            row=0, column=0, columnspan=2, sticky='w', pady=(0, 10)
        )
        ttk.Label(frm, text='Начальник отделения', style='Card.TLabel').grid(row=1, column=0, sticky='w', pady=(0, 6))
        self.head_name_var = tk.StringVar(value=head_name)
        ttk.Entry(frm, textvariable=self.head_name_var, width=28).grid(row=1, column=1, sticky='ew', pady=(0, 6), padx=(8, 0))

        btns = ttk.Frame(frm, style='Card.TFrame')
        btns.grid(row=2, column=0, columnspan=2, sticky='e', pady=(8, 0))
        ttk.Button(btns, text='Сохранить', command=self._ok, style='FlatPrimary.TButton').pack(side='right')
        ttk.Button(btns, text='Отмена', command=self.destroy).pack(side='right', padx=(0, 6))

    def _ok(self):
        self.result = self.head_name_var.get().strip()
        self.destroy()


class DiariesApp(tk.Tk):
    def __init__(self, repo: Repository, current_user: User):
        super().__init__()
        self.title(f'МедКарта+ — Дневники пациента — {current_user.full_name}')
        self.geometry('1500x900')
        self.minsize(1200, 720)
        self.configure(bg='#eef3f9')

        self.logo_img = None
        self._apply_app_icon()

        self.repo = repo
        self.current_user = current_user
        self.logout_requested = False
        self.current_patient = None
        self.current_entry_id = None
        self.loading_ui = False
        self.dirty = False
        self.autosave_after_id = None
        self.patient_map = {}
        self.visit_map = {}
        self.var_joint_exam = tk.BooleanVar(value=False)
        self.var_epicrisis = tk.BooleanVar(value=False)

        bind_clipboard_shortcuts(self)
        self._build_style()
        self._build_ui()
        self.clear_entry_ui()
        self.protocol('WM_DELETE_WINDOW', self.on_close)
        self.after(200, self.initial_load)

    def on_close(self):
        self.flush_pending_save()
        self.destroy()

    def logout(self):
        if not messagebox.askyesno('Подтверждение', 'Выйти из учётной записи?'):
            return
        self.flush_pending_save()
        self.logout_requested = True
        self.destroy()

    def open_user_management(self):
        UserManagementDialog(self, self.repo, self.current_user)

    def open_department_settings(self):
        DepartmentHeadsDialog(self, self.repo)

    def _apply_app_icon(self):
        icon_path = resource_path('icon.ico')
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception:
                pass

    def _build_style(self):
        style = ttk.Style(self)
        try:
            style.theme_use('clam')
        except Exception:
            pass
        style.configure('TFrame', background='#eef3f9')
        style.configure('Card.TFrame', background='white')
        style.configure('TLabel', background='#eef3f9', foreground='#111a2b', font=('Segoe UI', 10))
        style.configure('Card.TLabel', background='white', foreground='#111a2b', font=('Segoe UI', 10))
        style.configure('SectionHeader.TLabel', background='#eef3f9', foreground='#111a2b', font=('Segoe UI', 10, 'bold'))
        style.configure('Title.TLabel', background='white', foreground='#111a2b', font=('Segoe UI', 17, 'bold'))
        style.configure('SubTitle.TLabel', background='white', foreground='#7d8aa0', font=('Segoe UI', 9))
        style.configure('Header.TLabel', background='white', foreground='#111a2b', font=('Segoe UI', 10, 'bold'))

        style.configure('TButton', font=('Segoe UI', 10), padding=(10, 6), background='white', foreground='#111a2b', borderwidth=1, relief='solid', bordercolor='#c9d6e5')
        style.map('TButton', background=[('active', '#eff5ff'), ('disabled', '#f6f9fc')], bordercolor=[('active', '#2563eb'), ('disabled', '#dbe4ee')])

        style.configure('FlatPrimary.TButton', font=('Segoe UI', 10, 'bold'), padding=(12, 7), background='#2563eb', foreground='white', borderwidth=1, relief='solid', bordercolor='#2563eb')
        style.map('FlatPrimary.TButton', background=[('active', '#1d4ed8'), ('disabled', '#93c5fd')], bordercolor=[('active', '#1d4ed8'), ('disabled', '#93c5fd')])

        style.configure('FlatDanger.TButton', font=('Segoe UI', 10), padding=(10, 6), background='white', foreground='#dc2626', borderwidth=1, relief='solid', bordercolor='#f0c7c5')
        style.map('FlatDanger.TButton', background=[('active', '#fdeceb'), ('disabled', '#f6f9fc')], bordercolor=[('active', '#dc2626'), ('disabled', '#f0c7c5')])

        style.configure('TCheckbutton', background='#eef3f9', foreground='#111a2b', font=('Segoe UI', 10))
        style.map('TCheckbutton', background=[('active', '#eef3f9')])
        style.configure('Card.TCheckbutton', background='white', foreground='#111a2b', font=('Segoe UI', 10))
        style.map('Card.TCheckbutton', background=[('active', 'white')])
        style.configure('TCombobox', padding=4, fieldbackground='#f6f9fc')
        style.configure('Vertical.TScrollbar', background='#dbe4ee', troughcolor='#eef3f9', borderwidth=0, arrowsize=12)
        style.configure('Accent.TFrame', background='#2563eb')

    def _section_card(self, parent, title, **grid_kwargs):
        card = tk.Frame(parent, bg='white', highlightthickness=1, highlightbackground='#dbe4ee', highlightcolor='#dbe4ee', bd=0)
        card.grid(**grid_kwargs)
        header = tk.Frame(card, bg='#eef3f9')
        header.pack(fill='x')
        tk.Frame(header, bg='#2563eb', width=3).pack(side='left', fill='y')
        ttk.Label(header, text=title, style='SectionHeader.TLabel').pack(side='left', padx=9, pady=7, anchor='w')
        tk.Frame(card, bg='#dbe4ee', height=1).pack(fill='x')
        inner = ttk.Frame(card, style='Card.TFrame', padding=10)
        inner.pack(fill='both', expand=True)
        return inner

    def _build_ui(self):
        shell = ttk.Frame(self, padding=10)
        shell.pack(fill='both', expand=True)
        shell.columnconfigure(0, weight=1)
        shell.rowconfigure(3, weight=1)

        accent_bar = ttk.Frame(shell, style='Accent.TFrame', height=4)
        accent_bar.grid(row=0, column=0, sticky='ew')

        top_card_outer = FlatPanel(shell, padding=12)
        top_card_outer.grid(row=1, column=0, sticky='ew')
        top_card = top_card_outer.body
        top_card.columnconfigure(1, weight=1)
        top_card.columnconfigure(2, weight=1)

        logo_box = ttk.Frame(top_card, style='Card.TFrame')
        logo_box.grid(row=0, column=0, rowspan=2, sticky='nw', padx=(0, 12))
        logo_path = resource_path('logo.png')
        if os.path.exists(logo_path):
            try:
                self.logo_img = tk.PhotoImage(file=logo_path)
                width = max(1, self.logo_img.width())
                factor = max(1, width // 58)
                if factor > 1:
                    self.logo_img = self.logo_img.subsample(factor, factor)
                tk.Label(logo_box, image=self.logo_img, bg='white').pack(anchor='nw')
            except Exception:
                self.logo_img = None

        title_box = ttk.Frame(top_card, style='Card.TFrame')
        title_box.grid(row=0, column=1, sticky='nw')
        ttk.Label(title_box, text='МедКарта+', style='Title.TLabel').pack(anchor='w')
        ttk.Label(title_box, text=f'Врач: {self.current_user.full_name}', style='SubTitle.TLabel').pack(anchor='w', pady=(6, 0))

        account_row = ttk.Frame(top_card, style='Card.TFrame')
        account_row.grid(row=1, column=1, sticky='sw')
        if self.current_user.is_admin:
            ttk.Button(account_row, text='Пользователи', command=self.open_user_management).pack(side='left')
            ttk.Button(account_row, text='Отделения', command=self.open_department_settings).pack(side='left', padx=(6, 0))
        ttk.Button(account_row, text='Выйти', command=self.logout).pack(side='left', padx=(6, 0))

        actions = ttk.Frame(top_card, style='Card.TFrame')
        actions.grid(row=0, column=2, rowspan=2, sticky='ne')
        for i in range(3):
            actions.columnconfigure(i, weight=1)
        action_buttons = [
            ('Новая запись', self.create_visit_by_picker, 'FlatPrimary.TButton'),
            ('Экспорт Word', self.export_word_all, 'TButton'),
            ('Экспорт PDF', self.export_pdf_all, 'TButton'),
            ('Удалить запись', self.delete_selected_visits, 'FlatDanger.TButton'),
            ('Удалить пациента', self.delete_patient, 'FlatDanger.TButton'),
        ]
        for idx, (caption, cmd, style_name) in enumerate(action_buttons):
            r, c = divmod(idx, 3)
            ttk.Button(actions, text=caption, command=cmd, style=style_name).grid(
                row=r, column=c, padx=(6, 0), pady=(0 if r == 0 else 6, 0), sticky='ew'
            )

        ttk.Separator(shell, orient='horizontal').grid(row=2, column=0, sticky='ew', pady=(8, 10))

        content = ttk.Frame(shell)
        content.grid(row=3, column=0, sticky='nsew')
        content.columnconfigure(0, weight=32, uniform='main')
        content.columnconfigure(1, weight=68, uniform='main')
        content.rowconfigure(0, weight=1)

        left = ttk.Frame(content)
        left.grid(row=0, column=0, sticky='nsew', padx=(0, 10))
        left.rowconfigure(1, weight=1)
        left.columnconfigure(0, weight=1)

        gb_pat = self._section_card(left, 'Пациенты', row=0, column=0, sticky='nsew', pady=(0, 8))
        gb_pat.columnconfigure(0, weight=1)
        gb_pat.rowconfigure(3, weight=1)

        add_row = ttk.Frame(gb_pat, style='Card.TFrame')
        add_row.grid(row=0, column=0, sticky='ew')
        add_row.columnconfigure(0, weight=1)
        self.txt_new_fio = PlaceholderEntry(add_row, placeholder='ФИО нового пациента', bg=ENTRY_BG, relief='solid', bd=1, font=('Segoe UI', 10))
        self.txt_new_fio.grid(row=0, column=0, columnspan=3, sticky='ew', pady=(0, 6))
        self.birth_entry = PlaceholderEntry(add_row, placeholder='Дата рождения', bg=ENTRY_BG, relief='solid', bd=1, font=('Consolas', 10), width=14)
        self.birth_entry.grid(row=1, column=0, sticky='ew', padx=(0, 4))
        btn_birth_cal = ttk.Button(add_row, text='Дата', width=5, command=self.pick_birth_date)
        btn_birth_cal.grid(row=1, column=1, padx=(0, 6))
        Tooltip(btn_birth_cal, 'Выбрать дату рождения из календаря')
        ttk.Button(add_row, text='Добавить', command=self.add_patient, style='FlatPrimary.TButton').grid(row=1, column=2)

        search_row = ttk.Frame(gb_pat, style='Card.TFrame')
        search_row.grid(row=1, column=0, sticky='ew', pady=(8, 8))
        search_row.columnconfigure(0, weight=1)
        self.search_var = tk.StringVar()
        self.search_var.trace_add('write', lambda *_: self.reload_patients())
        self.search_entry = PlaceholderEntry(search_row, placeholder='Поиск пациента', textvariable=self.search_var, bg=ENTRY_BG, relief='solid', bd=1, font=('Segoe UI', 10))
        self.search_entry.grid(row=0, column=0, sticky='ew', padx=(0, 6))
        ttk.Button(search_row, text='Сбросить', command=self.clear_patient_search).grid(row=0, column=1)

        list_wrap = ttk.Frame(gb_pat, style='Card.TFrame')
        list_wrap.grid(row=3, column=0, columnspan=2, sticky='nsew')
        list_wrap.columnconfigure(0, weight=1)
        list_wrap.rowconfigure(0, weight=1)
        self.lst_patients = tk.Listbox(
            list_wrap, exportselection=False, font=('Segoe UI', 10), bd=0, relief='flat',
            activestyle='none', selectbackground='#eff5ff', selectforeground='#111a2b',
            highlightthickness=0
        )
        self.lst_patients.grid(row=0, column=0, sticky='nsew')
        self.lst_patients.bind('<<ListboxSelect>>', lambda e: self.on_patient_selected())
        pat_scroll = ttk.Scrollbar(list_wrap, orient='vertical', command=self.lst_patients.yview)
        self.lst_patients.configure(yscrollcommand=pat_scroll.set)
        pat_scroll.grid(row=0, column=1, sticky='ns')

        gb_vis = self._section_card(left, 'Записи', row=1, column=0, sticky='nsew')
        gb_vis.columnconfigure(0, weight=1)
        gb_vis.rowconfigure(0, weight=1)
        self.lst_visits = tk.Listbox(
            gb_vis, exportselection=False, selectmode=tk.EXTENDED, font=('Segoe UI', 10), bd=0, relief='flat',
            activestyle='none', selectbackground='#eff5ff', selectforeground='#111a2b',
            highlightthickness=0
        )
        self.lst_visits.grid(row=0, column=0, sticky='nsew')
        self.lst_visits.bind('<<ListboxSelect>>', lambda e: self.on_visit_selected())
        self.lst_visits.bind('<Delete>', lambda e: self.delete_selected_visits())
        vis_scroll = ttk.Scrollbar(gb_vis, orient='vertical', command=self.lst_visits.yview)
        self.lst_visits.configure(yscrollcommand=vis_scroll.set)
        vis_scroll.grid(row=0, column=1, sticky='ns')

        right_container = ttk.Frame(content)
        right_container.grid(row=0, column=1, sticky='nsew')
        right_container.columnconfigure(0, weight=1)
        right_container.rowconfigure(0, weight=1)

        right_canvas = tk.Canvas(right_container, bg='#eef3f9', highlightthickness=0)
        right_canvas.grid(row=0, column=0, sticky='nsew')
        right_scroll = ttk.Scrollbar(right_container, orient='vertical', command=right_canvas.yview)
        right_scroll.grid(row=0, column=1, sticky='ns')
        right_canvas.configure(yscrollcommand=right_scroll.set)

        right = ttk.Frame(right_canvas)
        right_window = right_canvas.create_window((0, 0), window=right, anchor='nw')
        right.columnconfigure(0, weight=1)
        right.bind('<Configure>', lambda _e: right_canvas.configure(scrollregion=right_canvas.bbox('all')))
        right_canvas.bind('<Configure>', lambda e: right_canvas.itemconfig(right_window, width=e.width))

        def _on_right_mousewheel(event):
            right_canvas.yview_scroll(int(-1 * (event.delta / 120)), 'units')

        right_canvas.bind('<Enter>', lambda _e: right_canvas.bind_all('<MouseWheel>', _on_right_mousewheel))
        right_canvas.bind('<Leave>', lambda _e: right_canvas.unbind_all('<MouseWheel>'))

        head_outer = FlatPanel(right, padding=(14, 10), accent_left=True)
        head_outer.grid(row=0, column=0, sticky='ew', pady=(0, 8))
        head = head_outer.body
        head.columnconfigure(1, weight=1)
        ttk.Label(head, text='Пациент:', style='Header.TLabel').grid(row=0, column=0, sticky='w')
        self.lbl_patient_info = ttk.Label(head, text='Пациент не выбран', style='Header.TLabel')
        self.lbl_patient_info.grid(row=0, column=1, sticky='w', padx=(8, 0))
        self.lbl_status = ttk.Label(head, text='Готово', style='Header.TLabel')
        self.lbl_status.grid(row=0, column=2, sticky='e')

        form = self._section_card(right, 'Основные данные', row=1, column=0, sticky='ew', pady=(0, 8))
        for i in range(4):
            form.columnconfigure(i, weight=1)

        ttk.Label(form, text='Дата и время', style='Card.TLabel').grid(row=0, column=0, sticky='w')
        date_row = ttk.Frame(form, style='Card.TFrame')
        date_row.grid(row=1, column=0, sticky='ew', padx=(0, 8))
        date_row.columnconfigure(0, weight=1)
        self.visit_entry = PlaceholderEntry(date_row, placeholder='ДД.ММ.ГГГГ ЧЧ:ММ', bg=ENTRY_BG, relief='solid', bd=1, font=('Consolas', 10), width=16)
        self.visit_entry.grid(row=0, column=0, sticky='ew', padx=(0, 4))
        btn_visit_cal = ttk.Button(date_row, text='Дата', width=5, command=self.pick_visit_datetime)
        btn_visit_cal.grid(row=0, column=1)
        Tooltip(btn_visit_cal, 'Выбрать дату и время осмотра')

        ttk.Label(form, text='Отделение', style='Card.TLabel').grid(row=0, column=1, sticky='w')
        self.cmb_dept = ttk.Combobox(form, values=['', *self.repo.list_departments()], state='readonly', width=12)
        self.cmb_dept.grid(row=1, column=1, sticky='ew', padx=(0, 8))

        ttk.Label(form, text='№ истории', style='Card.TLabel').grid(row=0, column=2, sticky='w')
        self.history_entry = PlaceholderEntry(form, placeholder='Номер истории болезни', bg=ENTRY_BG, relief='solid', bd=1, font=('Consolas', 10), width=14)
        self.history_entry.grid(row=1, column=2, sticky='ew', padx=(0, 8))

        ttk.Label(form, text='ФИО врача', style='Card.TLabel').grid(row=0, column=3, sticky='w')
        self.doctor_entry = PlaceholderEntry(form, placeholder='Лечащий врач', bg=ENTRY_BG, relief='solid', bd=1, font=('Segoe UI', 10), width=14)
        self.doctor_entry.grid(row=1, column=3, sticky='ew')

        type_row = ttk.Frame(form, style='Card.TFrame')
        type_row.grid(row=2, column=0, columnspan=4, sticky='ew', pady=(10, 0))
        self.chk_joint_exam = ttk.Checkbutton(
            type_row, text='Совместный осмотр с начальником отделения',
            variable=self.var_joint_exam, command=self.mark_dirty, style='Card.TCheckbutton'
        )
        self.chk_joint_exam.pack(side='left')
        self.chk_epicrisis = ttk.Checkbutton(
            type_row, text='Этапный эпикриз',
            variable=self.var_epicrisis, command=self.mark_dirty, style='Card.TCheckbutton'
        )
        self.chk_epicrisis.pack(side='left', padx=(16, 0))

        vitals = self._section_card(right, 'Витальные показатели', row=2, column=0, sticky='ew', pady=(0, 8))
        for i in range(5):
            vitals.columnconfigure(i, weight=1)

        self.pulse_entry = PlaceholderEntry(vitals, placeholder='Пульс', bg=ENTRY_BG, relief='solid', bd=1, font=('Consolas', 10), width=8)
        self.bp_entry = PlaceholderEntry(vitals, placeholder='САД/ДАД', bg=ENTRY_BG, relief='solid', bd=1, font=('Consolas', 10), width=8)
        self.rr_entry = PlaceholderEntry(vitals, placeholder='ЧД', bg=ENTRY_BG, relief='solid', bd=1, font=('Consolas', 10), width=8)
        self.spo2_entry = PlaceholderEntry(vitals, placeholder='SpO2', bg=ENTRY_BG, relief='solid', bd=1, font=('Consolas', 10), width=8)
        self.temp_entry = PlaceholderEntry(vitals, placeholder='t°', bg=ENTRY_BG, relief='solid', bd=1, font=('Consolas', 10), width=8)
        for col, label, widget in [
            (0, 'Пульс', self.pulse_entry),
            (1, 'АД', self.bp_entry),
            (2, 'ЧД', self.rr_entry),
            (3, 'SpO2', self.spo2_entry),
            (4, 't°', self.temp_entry),
        ]:
            ttk.Label(vitals, text=label, style='Card.TLabel').grid(row=0, column=col, sticky='w')
            widget.grid(row=1, column=col, sticky='ew', padx=(0, 8))

        gb_comp = self._section_card(right, 'Жалобы', row=3, column=0, sticky='nsew', pady=(0, 8))
        gb_comp.rowconfigure(0, weight=1)
        gb_comp.columnconfigure(0, weight=1)
        self.txt_complaints = TextField(gb_comp, wrap='word', font=('Segoe UI', 10), height=6, bg=ENTRY_BG, relief='solid', bd=1)
        self.txt_complaints.grid(row=0, column=0, sticky='nsew')

        gb_obj = self._section_card(right, 'Данные объективного обследования', row=4, column=0, sticky='nsew', pady=(0, 8))
        gb_obj.rowconfigure(0, weight=1)
        gb_obj.columnconfigure(0, weight=1)
        self.txt_objective = TextField(gb_obj, wrap='word', font=('Segoe UI', 10), height=10, bg=ENTRY_BG, relief='solid', bd=1)
        self.txt_objective.grid(row=0, column=0, sticky='nsew')

        gb_diag = self._section_card(right, 'Окончательный диагноз', row=5, column=0, sticky='ew', pady=(0, 8))
        gb_diag.columnconfigure(0, weight=1)
        self.txt_final_diagnosis = TextField(gb_diag, wrap='word', font=('Segoe UI', 10), height=3, bg=ENTRY_BG, relief='solid', bd=1)
        self.txt_final_diagnosis.grid(row=0, column=0, sticky='ew')

        gb_notes = self._section_card(right, 'Примечания', row=6, column=0, sticky='nsew')
        gb_notes.rowconfigure(0, weight=1)
        gb_notes.columnconfigure(0, weight=1)
        self.txt_notes = TextField(gb_notes, wrap='word', font=('Segoe UI', 10), height=6, bg=ENTRY_BG, relief='solid', bd=1)
        self.txt_notes.grid(row=0, column=0, sticky='nsew')

        for widget in [self.visit_entry, self.history_entry, self.doctor_entry, self.pulse_entry, self.bp_entry, self.rr_entry, self.spo2_entry, self.temp_entry]:
            widget.bind('<KeyRelease>', lambda _e: self.mark_dirty(), add='+')
            widget.bind('<FocusOut>', lambda _e: self.mark_dirty(), add='+')
        self.cmb_dept.bind('<<ComboboxSelected>>', lambda _e: self.mark_dirty())
        for txt in [self.txt_complaints, self.txt_objective, self.txt_final_diagnosis, self.txt_notes]:
            txt.bind('<<Modified>>', self._on_text_modified)

    def initial_load(self):
        self.reload_patients(force_select_first=True)

    def clear_patient_search(self):
        self.search_entry.set_value('')
        self.reload_patients(force_select_first=True)

    def _on_text_modified(self, event):
        if event.widget.edit_modified():
            event.widget.edit_modified(False)
            self.mark_dirty()

    def reload_patients(self, force_select_first: bool = False):
        filter_text = (self.search_var.get() or '').strip()
        if filter_text == getattr(self.search_entry, 'placeholder', '') or getattr(self.search_entry, '_placeholder_visible', False):
            filter_text = ''
        patients = self.repo.get_patients(self.current_user.id, filter_text)
        current_patient_id = self.current_patient.id if self.current_patient else None
        self.loading_ui = True
        try:
            self.lst_patients.delete(0, tk.END)
            self.patient_map.clear()
            selected_index = None
            for idx, p in enumerate(patients):
                display = f'{p.full_name} • {p.birth_date:%d.%m.%Y}'
                self.lst_patients.insert(tk.END, display)
                self.patient_map[idx] = p
                if current_patient_id and p.id == current_patient_id:
                    selected_index = idx
            if (selected_index is None and patients) and (force_select_first or self.current_patient is None):
                selected_index = 0
            if selected_index is not None:
                self.lst_patients.selection_set(selected_index)
                self.lst_patients.activate(selected_index)
                self.current_patient = self.patient_map.get(selected_index)
            else:
                self.current_patient = None
        finally:
            self.loading_ui = False
        if self.current_patient:
            self.lbl_patient_info.config(text=f'{self.current_patient.full_name} • {self.current_patient.birth_date:%d.%m.%Y}')
            if self.current_entry_id:
                self.reload_visits_keep_selection(self.current_entry_id)
            else:
                self.reload_visits()
        else:
            self.lbl_patient_info.config(text='Пациент не выбран')
            self.lst_visits.delete(0, tk.END)
            self.visit_map.clear()

    def on_patient_selected(self):
        if self.loading_ui:
            return
        self.flush_pending_save()
        sel = self.lst_patients.curselection()
        self.current_patient = self.patient_map.get(sel[0]) if sel else None
        self.current_entry_id = None
        self.lbl_patient_info.config(text='Пациент не выбран' if not self.current_patient else f'{self.current_patient.full_name} • {self.current_patient.birth_date:%d.%m.%Y}')
        self.reload_visits()
        self.clear_entry_ui()

    def reload_visits(self):
        self.lst_visits.delete(0, tk.END)
        self.visit_map.clear()
        if not self.current_patient:
            return
        items = self.repo.get_entry_list_items(self.current_patient.id)
        for idx, (entry_id, dt) in enumerate(items):
            self.lst_visits.insert(tk.END, dt.strftime('%d.%m.%Y %H:%M'))
            self.visit_map[idx] = entry_id

    def on_visit_selected(self):
        if self.loading_ui or not self.current_patient:
            return
        sel = self.lst_visits.curselection()
        target_entry_id = self.visit_map.get(sel[0]) if len(sel) == 1 else None
        self.flush_pending_save()
        if target_entry_id is None:
            self.current_entry_id = None
            self.clear_entry_ui()
            if len(sel) > 1:
                self.set_status(f'Выбрано записей: {len(sel)}', 'ready')
            return
        entry = self.repo.get_entry(target_entry_id)
        if entry:
            self.load_to_ui(entry)
            self.reload_visits_keep_selection(target_entry_id)

    @staticmethod
    def round_to_nearest_five_minutes(dt: datetime) -> datetime:
        rounded = round(dt.minute / 5) * 5
        if rounded == 60:
            dt = dt + timedelta(hours=1)
            rounded = 0
        return dt.replace(minute=rounded, second=0, microsecond=0)

    def load_to_ui(self, e: DiaryEntry):
        self.set_form_state(True)
        self.loading_ui = True
        try:
            self.current_entry_id = e.id
            self.visit_entry.set_value(self.round_to_nearest_five_minutes(e.visit_datetime).strftime('%d.%m.%Y %H:%M'))
            self.cmb_dept.set(e.department)
            self.history_entry.set_value(e.history_no or '')
            self.doctor_entry.set_value(e.doctor or '')
            self.pulse_entry.set_value('' if e.pulse is None else str(e.pulse))
            self.bp_entry.set_value('' if e.bp_sys is None or e.bp_dia is None else f'{e.bp_sys}/{e.bp_dia}')
            self.rr_entry.set_value('' if e.rr is None else str(e.rr))
            self.spo2_entry.set_value('' if e.spo2 is None else str(e.spo2))
            self.temp_entry.set_value('' if e.temperature is None else f'{e.temperature:.1f}')
            self.txt_complaints.set_value(e.complaints)
            self.txt_objective.set_value(e.objective)
            self.txt_final_diagnosis.set_value(e.final_diagnosis)
            self.txt_notes.set_value(e.notes)
            self.var_joint_exam.set(e.is_joint_exam)
            self.var_epicrisis.set(e.is_epicrisis)
            for widget in (self.pulse_entry, self.bp_entry, self.rr_entry, self.spo2_entry, self.temp_entry):
                widget.config(bg=ENTRY_BG)
            self.dirty = False
            self.set_status('Загружено', 'ready')
        finally:
            self.loading_ui = False

    def clear_entry_ui(self):
        self.set_form_state(True)
        self.loading_ui = True
        try:
            self.current_entry_id = None
            self.visit_entry.set_value(self.round_to_nearest_five_minutes(datetime.now()).strftime('%d.%m.%Y %H:%M'))
            self.cmb_dept.set(self.current_user.department)
            self.history_entry.set_value('')
            self.doctor_entry.set_value(self.current_user.full_name)
            self.pulse_entry.set_value('')
            self.bp_entry.set_value('')
            self.rr_entry.set_value('')
            self.spo2_entry.set_value('')
            self.temp_entry.set_value('')
            self.txt_complaints.set_value('')
            self.txt_objective.set_value('')
            self.txt_final_diagnosis.set_value('')
            self.txt_notes.set_value('')
            self.var_joint_exam.set(False)
            self.var_epicrisis.set(False)
            for widget in (self.pulse_entry, self.bp_entry, self.rr_entry, self.spo2_entry, self.temp_entry):
                widget.config(bg=ENTRY_BG)
            self.dirty = False
            self.set_status(
                'Нет активной записи — выберите или создайте запись' if self.current_patient else 'Выберите пациента слева',
                'ready'
            )
        finally:
            self.loading_ui = False
        self.set_form_state(False)

    def set_form_state(self, enabled: bool):
        state = 'normal' if enabled else 'disabled'
        for widget in (self.visit_entry, self.history_entry, self.doctor_entry,
                       self.pulse_entry, self.bp_entry, self.rr_entry, self.spo2_entry, self.temp_entry):
            widget.config(state=state)
        self.cmb_dept.config(state=('readonly' if enabled else 'disabled'))
        for txt in (self.txt_complaints, self.txt_objective, self.txt_final_diagnosis, self.txt_notes):
            txt.config(state=state)
        self.chk_joint_exam.config(state=state)
        self.chk_epicrisis.config(state=state)

    def pick_visit_datetime(self):
        current_text = self.visit_entry.get_value().strip()
        current_dt = datetime.now()
        if current_text:
            try:
                current_dt = parse_datetime_flexible(current_text)
            except Exception:
                pass

        dlg = CalendarDialog(self, title='Выбор даты посещения', initial_date=current_dt.date())
        self.wait_window(dlg)
        if not dlg.result_date:
            return

        win = tk.Toplevel(self)
        win.title('Время посещения')
        win.resizable(False, False)
        win.transient(self)
        win.grab_set()
        win.configure(bg='#eef3f9')

        outer = FlatPanel(win, padding=12)
        outer.pack(fill='both', expand=True, padx=12, pady=12)
        frm = outer.body
        tk.Label(frm, text=f'Дата: {dlg.result_date:%d.%m.%Y}', bg='white', fg='#111a2b', font=('Segoe UI', 11, 'bold')).grid(row=0, column=0, sticky='w', pady=(0, 8))
        ttk.Label(frm, text='Время (ЧЧ:ММ)', style='Card.TLabel').grid(row=1, column=0, sticky='w')
        time_var = tk.StringVar(value=current_dt.strftime('%H:%M'))
        ttk.Entry(frm, textvariable=time_var, width=10, font=('Consolas', 10)).grid(row=2, column=0, sticky='w', pady=(4, 0))

        def apply_dt():
            try:
                tm = datetime.strptime(time_var.get().strip(), '%H:%M').time()
            except Exception:
                messagebox.showerror('Ошибка', 'Время должно быть в формате ЧЧ:ММ.', parent=win)
                return
            dt = datetime.combine(dlg.result_date, tm)
            self.visit_entry.set_value(self.round_to_nearest_five_minutes(dt).strftime('%d.%m.%Y %H:%M'))
            self.mark_dirty()
            win.destroy()

        btns = ttk.Frame(frm, style='Card.TFrame')
        btns.grid(row=3, column=0, sticky='e', pady=(10, 0))
        ttk.Button(btns, text='OK', command=apply_dt, style='FlatPrimary.TButton').pack(side='left', padx=(0, 6))
        ttk.Button(btns, text='Отмена', command=win.destroy).pack(side='left')

    def pick_birth_date(self):
        cur = date.today()
        txt = self.birth_entry.get_value().strip()
        if txt:
            for fmt in ('%Y-%m-%d', '%d.%m.%Y', '%Y-%m-%d %H:%M:%S'):
                try:
                    cur = parse_date_flexible(txt)
                    break
                except Exception:
                    pass
        dlg = CalendarDialog(self, title='Дата рождения', initial_date=cur)
        self.wait_window(dlg)
        if dlg.result_date:
            self.birth_entry.set_value(dlg.result_date.strftime('%d.%m.%Y'))

    def _get_birth_date_value(self):
        txt = self.birth_entry.get_value().strip()
        for fmt in ('%Y-%m-%d', '%d.%m.%Y', '%Y-%m-%d %H:%M:%S'):
            try:
                return parse_date_flexible(txt)
            except Exception:
                pass
        raise ValueError('bad date')

    def add_patient(self):
        fio = self.txt_new_fio.get_value().strip()
        if not fio:
            messagebox.showwarning('Внимание', 'Введите ФИО.')
            return
        try:
            birth = self._get_birth_date_value()
        except Exception:
            messagebox.showerror('Ошибка', 'Дата рождения должна быть в формате ДД.ММ.ГГГГ.')
            return
        patient_id = self.repo.upsert_patient(self.current_user.id, fio, birth)
        self.txt_new_fio.set_value('')
        self.birth_entry.set_value('')
        self.reload_patients()
        for idx, p in self.patient_map.items():
            if p.id == patient_id:
                self.lst_patients.selection_clear(0, tk.END)
                self.lst_patients.selection_set(idx)
                self.lst_patients.activate(idx)
                self.on_patient_selected()
                break

    def create_visit_by_picker(self):
        if not self.current_patient:
            messagebox.showwarning('Внимание', 'Сначала выберите пациента.')
            return
        dlg = MultiDatePickerDialog(self, title='Выбор дат для новых записей')
        self.wait_window(dlg)
        dates = dlg.result_dates
        if not dates:
            return
        self.flush_pending_save()
        last = self.repo.get_last_entry(self.current_patient.id)
        created_id = None
        for d in dates:
            if self.repo.has_entry_on_date(self.current_patient.id, d):
                messagebox.showinfo('Информация', f'Запись на {d:%d.%m.%Y} уже создана.')
                continue
            dt = datetime.combine(d, datetime.min.time())
            new_id = self.repo.create_entry(self.current_patient.id, dt)
            e = self.repo.get_entry(new_id)
            if not e:
                continue
            if last:
                e.history_no = last.history_no
            e.department = self.current_user.department
            e.doctor = self.current_user.full_name
            self.repo.update_entry(e)
            created_id = new_id
        self.reload_visits()
        if created_id is not None:
            self.reload_visits_keep_selection(created_id)
            self.on_visit_selected()

    def mark_dirty(self):
        if self.loading_ui or not self.current_entry_id:
            return
        self.dirty = True
        self.set_status('…', 'warn')
        if self.autosave_after_id:
            self.after_cancel(self.autosave_after_id)
        self.autosave_after_id = self.after(450, self.save_current)

    def flush_pending_save(self):
        if self.autosave_after_id:
            self.after_cancel(self.autosave_after_id)
            self.autosave_after_id = None
            self.save_current()

    STATUS_COLORS = {
        'ready': '#7d8aa0',
        'warn': '#b45309',
        'ok': '#0f8b6c',
        'error': '#dc2626',
    }

    def set_status(self, text: str, kind: str = 'ready'):
        self.lbl_status.config(text=text, foreground=self.STATUS_COLORS.get(kind, self.STATUS_COLORS['ready']))

    def save_current(self):
        self.autosave_after_id = None
        if self.loading_ui or not self.current_patient or not self.current_entry_id:
            return
        e = self.repo.get_entry(self.current_entry_id)
        if not e:
            return
        try:
            visit_dt = parse_datetime_flexible(self.visit_entry.get_value().strip())
        except Exception:
            self.set_status('Ошибка даты — формат ДД.ММ.ГГГГ ЧЧ:ММ', 'error')
            return
        e.visit_datetime = self.round_to_nearest_five_minutes(visit_dt)
        e.department = self.cmb_dept.get().strip()
        e.history_no = self.history_entry.get_value().strip()
        e.doctor = self.doctor_entry.get_value().strip()
        e.complaints = self.txt_complaints.get_value().strip()
        e.objective = self.txt_objective.get_value().strip()
        e.final_diagnosis = self.txt_final_diagnosis.get_value().strip()
        e.notes = self.txt_notes.get_value().strip()
        e.is_joint_exam = self.var_joint_exam.get()
        e.is_epicrisis = self.var_epicrisis.get()

        pulse_raw = self.pulse_entry.get_value().strip()
        e.pulse = self._parse_int(pulse_raw)
        rr_raw = self.rr_entry.get_value().strip()
        e.rr = self._parse_int(rr_raw)
        spo2_raw = self.spo2_entry.get_value().strip()
        e.spo2 = self._parse_int(spo2_raw)
        temp_raw = self.temp_entry.get_value().strip()
        e.temperature = self._parse_float(temp_raw)
        bp_raw = self.bp_entry.get_value().strip()
        if '/' in bp_raw:
            left, right = bp_raw.split('/', 1)
            e.bp_sys = self._parse_int(left.strip())
            e.bp_dia = self._parse_int(right.strip())
            bp_invalid = e.bp_sys is None or e.bp_dia is None
        else:
            e.bp_sys = None
            e.bp_dia = None
            bp_invalid = bool(bp_raw)

        invalid_any = self._mark_invalid(self.pulse_entry, pulse_raw, e.pulse)
        invalid_any |= self._mark_invalid(self.rr_entry, rr_raw, e.rr)
        invalid_any |= self._mark_invalid(self.spo2_entry, spo2_raw, e.spo2)
        invalid_any |= self._mark_invalid(self.temp_entry, temp_raw, e.temperature)
        self.bp_entry.config(bg='#fdeceb' if bp_invalid else ENTRY_BG)
        invalid_any |= bp_invalid

        self.repo.update_entry(e)
        self.dirty = False
        if invalid_any:
            self.set_status('Сохранено (проверьте выделенные показатели)', 'warn')
        else:
            self.set_status('Сохранено', 'ok')
        self.reload_visits_keep_selection(self.current_entry_id)

    @staticmethod
    def _mark_invalid(widget, raw: str, parsed) -> bool:
        invalid = bool(raw) and parsed is None
        widget.config(bg='#fdeceb' if invalid else ENTRY_BG)
        return invalid

    @staticmethod
    def _parse_int(value: str):
        try:
            return int(value)
        except Exception:
            return None

    @staticmethod
    def _parse_float(value: str):
        try:
            return float(value.replace(',', '.'))
        except Exception:
            return None

    def reload_visits_keep_selection(self, entry_id: int):
        self.loading_ui = True
        try:
            self.reload_visits()
            for idx, eid in self.visit_map.items():
                if eid == entry_id:
                    self.lst_visits.selection_clear(0, tk.END)
                    self.lst_visits.selection_set(idx)
                    self.lst_visits.activate(idx)
                    break
        finally:
            self.loading_ui = False

    def delete_selected_visits(self):
        if not self.current_patient:
            return
        sel = list(self.lst_visits.curselection())
        if not sel:
            return
        ids = [self.visit_map[i] for i in sel if i in self.visit_map]
        if not ids:
            return
        # Autosave can change the selection when it reloads the list.
        if self.current_entry_id not in ids:
            self.flush_pending_save()
        if not messagebox.askyesno('Подтверждение', f'Удалить выбранные записи: {len(ids)}?'):
            return
        keep_index = sel[0]
        for entry_id in ids:
            self.repo.delete_entry(entry_id)
        self.reload_visits()
        if self.lst_visits.size() > 0:
            if keep_index >= self.lst_visits.size():
                keep_index = self.lst_visits.size() - 1
            self.lst_visits.selection_set(keep_index)
            self.on_visit_selected()
        else:
            self.clear_entry_ui()

    def delete_patient(self):
        if not self.current_patient:
            return
        if not messagebox.askyesno('Подтверждение', f'Удалить пациента «{self.current_patient.full_name}» и все его записи?'):
            return
        self.flush_pending_save()
        self.repo.delete_patient(self.current_user.id, self.current_patient.id)
        self.current_patient = None
        self.current_entry_id = None
        self.reload_patients()
        self.lst_visits.delete(0, tk.END)
        self.clear_entry_ui()
        self.lbl_patient_info.config(text='Пациент не выбран')

    def export_word_all(self):
        if not self.current_patient:
            messagebox.showwarning('Внимание', 'Выберите пациента.')
            return
        self.flush_pending_save()
        entries = self.repo.get_entries_asc(self.current_patient.id)
        if not entries:
            messagebox.showwarning('Внимание', 'Нет записей.')
            return
        surname = (self.current_patient.full_name.split()[0] if self.current_patient.full_name.strip() else 'Пациент')
        path = filedialog.asksaveasfilename(
            title='Сохранить дневники в Word',
            initialfile=f'Дневники {surname}.docx',
            defaultextension='.docx',
            filetypes=[('Word документ', '*.docx')]
        )
        if not path:
            return
        try:
            Exporters.export_docx(self.current_patient, entries, path, head_lookup=self.repo.get_department_head)
            messagebox.showinfo('Готово', f'Файл сохранён:\n{path}')
        except Exception as ex:
            messagebox.showerror('Ошибка', str(ex))

    def export_pdf_all(self):
        if not self.current_patient:
            messagebox.showwarning('Внимание', 'Выберите пациента.')
            return
        self.flush_pending_save()
        entries = self.repo.get_entries_asc(self.current_patient.id)
        if not entries:
            messagebox.showwarning('Внимание', 'Нет записей.')
            return
        surname = (self.current_patient.full_name.split()[0] if self.current_patient.full_name.strip() else 'Пациент')
        path = filedialog.asksaveasfilename(
            title='Сохранить дневники в PDF',
            initialfile=f'Дневники {surname}.pdf',
            defaultextension='.pdf',
            filetypes=[('PDF документ', '*.pdf')]
        )
        if not path:
            return
        try:
            Exporters.export_pdf(self.current_patient, entries, path, head_lookup=self.repo.get_department_head)
            messagebox.showinfo('Готово', f'Файл сохранён:\n{path}')
        except Exception as ex:
            messagebox.showerror('Ошибка', str(ex))


def main():
    db_path = resolve_db_path()
    backup_database(db_path)
    repo = Repository(db_path)

    while True:
        if repo.get_user_count() == 0:
            setup = SetupAdminWindow(repo)
            setup.mainloop()
            if not setup.created_user:
                return

        login = LoginWindow(repo)
        login.mainloop()
        user = login.result_user
        if user is None:
            return

        app = DiariesApp(repo, user)
        app.mainloop()
        if not app.logout_requested:
            return


if __name__ == '__main__':
    main()
