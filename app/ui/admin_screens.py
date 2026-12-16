from psycopg2 import errors
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox,
                               QFormLayout, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QListWidget, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem,
                               QTabWidget, QVBoxLayout, QWidget)

from app import auth, db


class UsersWidget(QWidget):
    def __init__(self, session):
        super().__init__()
        self.session = session
        self.current_id = None
        self.users = []
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.username = QLineEdit()
        self.full_name = QLineEdit()
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.pw.setPlaceholderText("سيبها فاضية لو مش عايز تغيرها")
        self.role = QComboBox()
        self.active = QCheckBox("نشط")
        self.active.setChecked(True)
        form.addRow("اسم المستخدم", self.username)
        form.addRow("الاسم", self.full_name)
        form.addRow("كلمة المرور", self.pw)
        form.addRow("الدور", self.role)
        form.addRow("", self.active)
        lay.addLayout(form)
        btns = QHBoxLayout()
        b_new, b_save = QPushButton("جديد"), QPushButton("حفظ")
        btns.addWidget(b_new)
        btns.addWidget(b_save)
        btns.addStretch()
        lay.addLayout(btns)
        b_new.clicked.connect(self.new)
        b_save.clicked.connect(self.save)
        self.grid = QTableWidget(0, 4)
        self.grid.setHorizontalHeaderLabels(["المستخدم", "الاسم", "الدور", "الحالة"])
        self.grid.verticalHeader().setVisible(False)
        self.grid.setAlternatingRowColors(True)
        self.grid.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.grid.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.grid.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.grid.itemSelectionChanged.connect(self.on_select)
        lay.addWidget(self.grid, 1)
        self.refresh()

    def refresh(self):
        self.role.clear()
        for r in db.query("SELECT id, name FROM roles ORDER BY id"):
            self.role.addItem(r["name"], r["id"])
        self.users = db.query(
            "SELECT u.*, r.name AS role_name FROM users u JOIN roles r ON r.id=u.role_id ORDER BY u.id")
        self.grid.blockSignals(True)
        self.grid.setRowCount(len(self.users))
        for i, u in enumerate(self.users):
            vals = [u["username"], u["full_name"], u["role_name"], "نشط" if u["active"] else "موقوف"]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(v)
                it.setData(Qt.ItemDataRole.UserRole, u["id"])
                self.grid.setItem(i, j, it)
        self.grid.blockSignals(False)

    def on_select(self):
        row = self.grid.currentRow()
        if row < 0 or self.grid.item(row, 0) is None:
            return
        uid = self.grid.item(row, 0).data(Qt.ItemDataRole.UserRole)
        u = next((x for x in self.users if x["id"] == uid), None)
        if u is None:
            return
        self.current_id = uid
        self.username.setText(u["username"])
        self.full_name.setText(u["full_name"])
        self.pw.clear()
        self.role.setCurrentIndex(max(0, self.role.findData(u["role_id"])))
        self.active.setChecked(u["active"])

    def new(self):
        self.current_id = None
        for e in (self.username, self.full_name, self.pw):
            e.clear()
        self.active.setChecked(True)
        self.grid.clearSelection()
        self.username.setFocus()

    def save(self):
        username = self.username.text().strip()
        pw = self.pw.text()
        if not username:
            QMessageBox.warning(self, "تنبيه", "اكتب اسم المستخدم")
            return
        if self.current_id is None and not pw:
            QMessageBox.warning(self, "تنبيه", "اكتب كلمة مرور للمستخدم الجديد")
            return
        if self.current_id == self.session.user_id and not self.active.isChecked():
            QMessageBox.warning(self, "تنبيه", "ما ينفعش توقف المستخدم اللي داخل بيه")
            return
        try:
            if self.current_id is None:
                db.query("INSERT INTO users(username, full_name, password_hash, role_id, active) "
                         "VALUES (%s,%s,%s,%s,%s)",
                         (username, self.full_name.text().strip(), auth.hash_password(pw),
                          self.role.currentData(), self.active.isChecked()))
            else:
                db.query("UPDATE users SET username=%s, full_name=%s, role_id=%s, active=%s WHERE id=%s",
                         (username, self.full_name.text().strip(), self.role.currentData(),
                          self.active.isChecked(), self.current_id))
                if pw:
                    db.query("UPDATE users SET password_hash=%s WHERE id=%s",
                             (auth.hash_password(pw), self.current_id))
        except errors.UniqueViolation:
            QMessageBox.warning(self, "تنبيه", "اسم المستخدم ده موجود قبل كده")
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        self.refresh()
        self.new()


class RolesWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.role_ids = []
        self.is_admin_role = False
        h = QHBoxLayout(self)

        left = QVBoxLayout()
        self.list = QListWidget()
        self.list.setFixedWidth(180)
        b_new = QPushButton("دور جديد")
        b_new.clicked.connect(self.new_role)
        left.addWidget(self.list, 1)
        left.addWidget(b_new)
        h.addLayout(left)

        right = QVBoxLayout()
        form = QFormLayout()
        self.name = QLineEdit()
        self.prices = QCheckBox("يشوف الأسعار والتكاليف")
        form.addRow("اسم الدور", self.name)
        form.addRow("", self.prices)
        right.addLayout(form)
        self.note = QLabel("")
        right.addWidget(self.note)
        self.grid = QTableWidget(len(auth.SCREENS), 3)
        self.grid.setHorizontalHeaderLabels(["الشاشة", "عرض", "تعديل"])
        self.grid.verticalHeader().setVisible(False)
        self.grid.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for r, (_, title) in enumerate(auth.SCREENS):
            it = QTableWidgetItem(title)
            it.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.grid.setItem(r, 0, it)
        right.addWidget(self.grid, 1)
        b_save = QPushButton("حفظ الصلاحيات")
        b_save.clicked.connect(self.save)
        right.addWidget(b_save)
        h.addLayout(right, 1)

        self.list.currentRowChanged.connect(self.load_role)
        self.refresh()

    def refresh(self, select_id=None):
        roles = db.query("SELECT id, name FROM roles ORDER BY id")
        self.list.blockSignals(True)
        self.list.clear()
        self.role_ids = [r["id"] for r in roles]
        for r in roles:
            self.list.addItem(r["name"])
        self.list.blockSignals(False)
        if self.role_ids:
            idx = self.role_ids.index(select_id) if select_id in self.role_ids else 0
            self.list.setCurrentRow(idx)
            self.load_role(idx)

    def _set_check(self, row, col, checked, enabled):
        it = QTableWidgetItem()
        flags = Qt.ItemFlag.ItemIsEnabled
        if enabled:
            flags |= Qt.ItemFlag.ItemIsUserCheckable
        it.setFlags(flags)
        it.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        self.grid.setItem(row, col, it)

    def load_role(self, idx):
        if idx < 0 or idx >= len(self.role_ids):
            return
        rid = self.role_ids[idx]
        role = db.query("SELECT * FROM roles WHERE id=%s", (rid,))[0]
        perms = {p["screen_key"]: p for p in
                 db.query("SELECT * FROM role_permissions WHERE role_id=%s", (rid,))}
        self.is_admin_role = role["is_admin"]
        self.name.setText(role["name"])
        self.prices.setChecked(role["see_prices"] or role["is_admin"])
        self.prices.setEnabled(not role["is_admin"])
        self.note.setText("دور المدير له كل الصلاحيات ولا يمكن تعديلها." if role["is_admin"] else "")
        for r, (key, _) in enumerate(auth.SCREENS):
            p = perms.get(key)
            on = role["is_admin"]
            self._set_check(r, 1, on or bool(p and p["can_view"]), not on)
            self._set_check(r, 2, on or bool(p and p["can_edit"]), not on)

    def new_role(self):
        try:
            n = len(self.role_ids) + 1
            rid = db.query("INSERT INTO roles(name) VALUES (%s) RETURNING id",
                           (f"دور جديد {n}",))[0]["id"]
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        self.refresh(select_id=rid)

    def save(self):
        idx = self.list.currentRow()
        if idx < 0:
            return
        rid = self.role_ids[idx]
        name = self.name.text().strip()
        if not name:
            QMessageBox.warning(self, "تنبيه", "اكتب اسم الدور")
            return
        try:
            if self.is_admin_role:
                db.query("UPDATE roles SET name=%s WHERE id=%s", (name, rid))
            else:
                with db.transaction() as cur:
                    cur.execute("UPDATE roles SET name=%s, see_prices=%s WHERE id=%s",
                                (name, self.prices.isChecked(), rid))
                    cur.execute("DELETE FROM role_permissions WHERE role_id=%s", (rid,))
                    for r, (key, _) in enumerate(auth.SCREENS):
                        edit = self.grid.item(r, 2).checkState() == Qt.CheckState.Checked
                        view = self.grid.item(r, 1).checkState() == Qt.CheckState.Checked or edit
                        if view:
                            cur.execute("INSERT INTO role_permissions(role_id, screen_key, can_view, can_edit) "
                                        "VALUES (%s,%s,TRUE,%s)", (rid, key, edit))
        except errors.UniqueViolation:
            QMessageBox.warning(self, "تنبيه", "اسم الدور ده موجود قبل كده")
            return
        except Exception as ex:
            QMessageBox.critical(self, "خطأ", str(ex))
            return
        QMessageBox.information(self, "تم", "اتحفظت الصلاحيات (تظهر للمستخدم عند الدخول القادم)")
        self.refresh(select_id=rid)


class UsersAdminScreen(QTabWidget):
    def __init__(self, session):
        super().__init__()
        self.users = UsersWidget(session)
        self.roles = RolesWidget()
        self.addTab(self.users, "المستخدمون")
        self.addTab(self.roles, "الأدوار والصلاحيات")

    def refresh(self):
        self.users.refresh()
        self.roles.refresh()
