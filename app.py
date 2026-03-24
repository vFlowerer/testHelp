from __future__ import annotations

import io
import json
import os
import re
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from typing import Any, Optional

from flask import Flask, jsonify, render_template, request, send_file, send_from_directory
from flask_cors import CORS
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from openpyxl import Workbook, load_workbook
from werkzeug.security import check_password_hash, generate_password_hash


# -----------------------------
# 配置与常量（可按需调整）
# -----------------------------
DB_PATH = os.path.join(os.path.dirname(__file__), "data.sqlite3")
TOKEN_MAX_AGE_SECONDS = 60 * 60 * 24  # 默认 1 天
TOKEN_REMEMBER_MAX_AGE_SECONDS = 60 * 60 * 24 * 30  # “记住我” 30 天

RESET_CODE_TTL_SECONDS = 10 * 60  # 重置验证码 10 分钟

# 原型要求：任教科目、年级可选择
SUBJECT_OPTIONS = [
    "语文",
    "数学",
    "英语",
    "物理",
    "化学",
    "生物",
    "历史",
    "地理",
    "政治",
    "信息技术",
    "体育",
    "音乐",
    "美术",
]

GRADE_OPTIONS = [
    "一年级",
    "二年级",
    "三年级",
    "四年级",
    "五年级",
    "六年级",
    "七年级",
    "八年级",
    "九年级",
    "高一",
    "高二",
    "高三",
]


def create_app() -> Flask:
    app = Flask(__name__, template_folder="templates")
    # 用于签发/校验登录 Token（生产环境请改为安全随机值，并通过环境变量注入）
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-key-change-me")

    # 前端与 API 不同域名时（如 Netlify + 其他主机）浏览器会拦截请求，需 CORS
    _cors = (os.environ.get("ALLOWED_ORIGINS") or "").strip()
    if _cors:
        CORS(
            app,
            resources={r"/api/*": {"origins": [o.strip() for o in _cors.split(",") if o.strip()]}},
        )
    else:
        CORS(app, resources={r"/api/*": {"origins": "*"}})

    init_db()

    @app.get("/")
    def index():
        # 优先使用 Naive UI 版 SPA（npm run build 后生成）；否则使用旧版 Element Plus 模板
        spa_index = os.path.join(app.static_folder or "static", "spa", "index.html")
        if os.path.isfile(spa_index):
            return send_file(spa_index)
        return render_template("index.html")

    @app.route("/assets/<path:filename>")
    def spa_assets(filename: str):
        """Naive UI SPA 静态资源"""
        spa_dir = os.path.join(app.static_folder or "static", "spa", "assets")
        return send_from_directory(spa_dir, filename)

    @app.get("/api/meta")
    def meta():
        return ok(
            {
                "subjects": SUBJECT_OPTIONS,
                "grades": GRADE_OPTIONS,
            }
        )

    # -----------------------------
    # 账号体系
    # -----------------------------
    @app.post("/api/auth/register")
    def register():
        payload = request.get_json(silent=True) or {}

        username = (payload.get("username") or "").strip()
        password = payload.get("password") or ""
        email = (payload.get("email") or "").strip()
        phone = (payload.get("phone") or "").strip()
        subject = (payload.get("subject") or "").strip()
        grade = (payload.get("grade") or "").strip()
        bio = (payload.get("bio") or "").strip()

        # 后端也做一次校验（前端校验仅是体验优化）
        v = validate_register(username, password, email, phone, subject, grade)
        if v is not None:
            return fail(v, 400)

        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO users (username, password_hash, email, phone, subject, grade, bio, avatar_path, created_at, last_login_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    username,
                    generate_password_hash(password),
                    email,
                    phone,
                    subject,
                    grade,
                    bio,
                    "",
                    datetime.utcnow().isoformat(timespec="seconds") + "Z",
                    None,
                ),
            )
            conn.commit()
        except sqlite3.IntegrityError as e:
            # 唯一约束冲突：用户名/邮箱/手机号已存在
            msg = str(e).lower()
            if "users.username" in msg:
                return fail("该用户名已被注册", 409)
            if "users.email" in msg:
                return fail("该邮箱已被注册", 409)
            if "users.phone" in msg:
                return fail("该手机号已被注册", 409)
            return fail("注册失败：数据冲突", 409)
        finally:
            conn.close()

        return ok({"message": "注册成功"})

    @app.post("/api/auth/login")
    def login():
        payload = request.get_json(silent=True) or {}
        username = (payload.get("username") or "").strip()
        password = payload.get("password") or ""
        remember = bool(payload.get("remember"))

        if not username or not password:
            return fail("请输入用户名和密码", 400)

        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT id, username, password_hash, email, phone, subject, grade, created_at, last_login_at FROM users WHERE username = ?",
                (username,),
            )
            row = cur.fetchone()
        finally:
            conn.close()

        if row is None:
            # 原型里出现过 “Invalid credentials”，这里统一中文
            return fail("用户名或密码错误", 401)

        if not check_password_hash(row["password_hash"], password):
            return fail("用户名或密码错误", 401)

        now = datetime.utcnow().isoformat(timespec="seconds") + "Z"
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO login_records (user_id, login_at, ip, user_agent) VALUES (?, ?, ?, ?)",
                (
                    row["id"],
                    now,
                    request.headers.get("X-Forwarded-For", request.remote_addr or ""),
                    request.headers.get("User-Agent", ""),
                ),
            )
            cur.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now, row["id"]))
            conn.commit()
        finally:
            conn.close()

        token = sign_token(
            {"uid": row["id"], "remember": remember},
            app.config["SECRET_KEY"],
            max_age_seconds=(TOKEN_REMEMBER_MAX_AGE_SECONDS if remember else TOKEN_MAX_AGE_SECONDS),
        )
        return ok(
            {
                "token": token,
                "user": {
                    "id": row["id"],
                    "username": row["username"],
                    "email": row["email"],
                    "phone": row["phone"],
                    "subject": row["subject"],
                    "grade": row["grade"],
                    "created_at": row["created_at"],
                    "last_login_at": now,
                },
            }
        )

    @app.get("/api/me")
    def me():
        token = get_bearer_token(request)
        if not token:
            return fail("未登录或登录已过期", 401)

        try:
            data = verify_token(token, app.config["SECRET_KEY"])
        except SignatureExpired:
            return fail("登录已过期，请重新登录", 401)
        except BadSignature:
            return fail("无效的登录凭证", 401)

        uid = int(data.get("uid") or 0)
        if uid <= 0:
            return fail("无效的登录凭证", 401)

        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT id, username, email, phone, subject, grade, bio, avatar_path, created_at, last_login_at
                FROM users WHERE id = ?
                """,
                (uid,),
            )
            row = cur.fetchone()
        finally:
            conn.close()

        if row is None:
            return fail("用户不存在", 404)

        return ok(
            {
                "id": row["id"],
                "username": row["username"],
                "email": row["email"],
                "phone": row["phone"],
                "subject": row["subject"],
                "grade": row["grade"],
                "bio": row["bio"],
                "avatar_path": row["avatar_path"],
                "created_at": row["created_at"],
                "last_login_at": row["last_login_at"],
            }
        )

    @app.get("/api/account/login-records")
    def login_records():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT login_at, ip, user_agent
                FROM login_records
                WHERE user_id = ?
                ORDER BY login_at DESC
                LIMIT 20
                """,
                (uid,),
            )
            rows = [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()
        return ok({"items": rows})

    @app.post("/api/account/profile")
    def update_profile():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        payload = request.get_json(silent=True) or {}
        subject = (payload.get("subject") or "").strip()
        grade = (payload.get("grade") or "").strip()
        bio = (payload.get("bio") or "").strip()
        if subject and subject not in SUBJECT_OPTIONS:
            return fail("任教科目不合法", 400)
        if grade and grade not in GRADE_OPTIONS:
            return fail("年级不合法", 400)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                "UPDATE users SET subject = COALESCE(NULLIF(?, ''), subject), grade = COALESCE(NULLIF(?, ''), grade), bio = ? WHERE id = ?",
                (subject, grade, bio, uid),
            )
            conn.commit()
        finally:
            conn.close()
        return ok({"message": "保存成功"})

    @app.post("/api/account/password/change")
    def change_password():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        payload = request.get_json(silent=True) or {}
        old_password = payload.get("old_password") or ""
        new_password = payload.get("new_password") or ""
        if not old_password or not new_password:
            return fail("请输入原密码和新密码", 400)
        if len(new_password) < 6:
            return fail("新密码至少 6 位", 400)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute("SELECT password_hash FROM users WHERE id = ?", (uid,))
            row = cur.fetchone()
            if row is None:
                return fail("用户不存在", 404)
            if not check_password_hash(row["password_hash"], old_password):
                return fail("原密码不正确", 400)
            cur.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(new_password), uid),
            )
            conn.commit()
        finally:
            conn.close()
        return ok({"message": "修改成功"})

    @app.post("/api/account/password/reset/request")
    def reset_password_request():
        payload = request.get_json(silent=True) or {}
        account = (payload.get("account") or "").strip()  # 手机号或邮箱
        if not account:
            return fail("请输入手机号或邮箱", 400)

        conn = db()
        try:
            cur = conn.cursor()
            if "@" in account:
                cur.execute("SELECT id FROM users WHERE email = ?", (account,))
            else:
                cur.execute("SELECT id FROM users WHERE phone = ?", (account,))
            row = cur.fetchone()
            if row is None:
                return fail("账号不存在", 404)
            code = f"{secrets.randbelow(1000000):06d}"
            expires_at = (datetime.utcnow() + timedelta(seconds=RESET_CODE_TTL_SECONDS)).isoformat(timespec="seconds") + "Z"
            cur.execute(
                "INSERT INTO reset_codes (user_id, code, expires_at, used) VALUES (?, ?, ?, 0)",
                (row["id"], code, expires_at),
            )
            conn.commit()
        finally:
            conn.close()

        # Demo 版：不接短信/邮箱网关，直接返回验证码（前端会提示“演示环境”）
        return ok({"message": "验证码已发送（演示环境直接返回）", "code": code, "expires_at": expires_at})

    @app.post("/api/account/password/reset/confirm")
    def reset_password_confirm():
        payload = request.get_json(silent=True) or {}
        account = (payload.get("account") or "").strip()
        code = (payload.get("code") or "").strip()
        new_password = payload.get("new_password") or ""
        if not account or not code or not new_password:
            return fail("请填写完整信息", 400)
        if len(new_password) < 6:
            return fail("新密码至少 6 位", 400)

        now = datetime.utcnow()
        conn = db()
        try:
            cur = conn.cursor()
            if "@" in account:
                cur.execute("SELECT id FROM users WHERE email = ?", (account,))
            else:
                cur.execute("SELECT id FROM users WHERE phone = ?", (account,))
            u = cur.fetchone()
            if u is None:
                return fail("账号不存在", 404)
            uid = int(u["id"])

            cur.execute(
                """
                SELECT id, expires_at, used
                FROM reset_codes
                WHERE user_id = ? AND code = ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (uid, code),
            )
            r = cur.fetchone()
            if r is None:
                return fail("验证码不正确", 400)
            if int(r["used"]) == 1:
                return fail("验证码已使用", 400)
            expires_at = datetime.fromisoformat(str(r["expires_at"]).replace("Z", "+00:00")).replace(tzinfo=None)
            if now > expires_at:
                return fail("验证码已过期", 400)

            cur.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (generate_password_hash(new_password), uid),
            )
            cur.execute("UPDATE reset_codes SET used = 1 WHERE id = ?", (r["id"],))
            conn.commit()
        finally:
            conn.close()
        return ok({"message": "重置成功，请使用新密码登录"})

    @app.get("/api/account/export")
    def export_account_data():
        # 数据手动导出备份：导出“当前用户”相关数据为 JSON（后续可扩展为ZIP）
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute("SELECT id, username, email, phone, subject, grade, bio, avatar_path, created_at, last_login_at FROM users WHERE id = ?", (uid,))
            user_row = cur.fetchone()
            cur.execute("SELECT login_at, ip, user_agent FROM login_records WHERE user_id = ? ORDER BY login_at DESC LIMIT 50", (uid,))
            login_rows = [dict(r) for r in cur.fetchall()]
            cur.execute("SELECT id, name, student_no, gender, contact, parent_name, parent_phone, group_id, created_at FROM students WHERE user_id = ? ORDER BY id DESC", (uid,))
            students = [dict(r) for r in cur.fetchall()]
            cur.execute("SELECT id, name, created_at FROM student_groups WHERE user_id = ? ORDER BY id DESC", (uid,))
            groups = [dict(r) for r in cur.fetchall()]
            cur.execute("SELECT id, title, description, due_at, remind, completed, created_at FROM todos WHERE user_id = ? ORDER BY id DESC", (uid,))
            todos = [dict(r) for r in cur.fetchall()]
            cur.execute("SELECT id, day, student_id, status, created_at FROM attendance WHERE user_id = ? ORDER BY id DESC", (uid,))
            attendance = [dict(r) for r in cur.fetchall()]
            cur.execute("SELECT id, name, subject, exam_date, created_at FROM exams WHERE user_id = ? ORDER BY id DESC", (uid,))
            exams = [dict(r) for r in cur.fetchall()]
            cur.execute("SELECT id, exam_id, student_id, score, created_at FROM scores WHERE user_id = ? ORDER BY id DESC", (uid,))
            scores = [dict(r) for r in cur.fetchall()]
            cur.execute("SELECT id, name, chapter, definition, examples, notes, created_at FROM kg_nodes WHERE user_id = ?", (uid,))
            kg_nodes = [dict(r) for r in cur.fetchall()]
            cur.execute("SELECT id, from_id, to_id, rel_type, created_at FROM kg_edges WHERE user_id = ?", (uid,))
            kg_edges = [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()

        data = {
            "exported_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
            "user": dict(user_row) if user_row else None,
            "login_records": login_rows,
            "students": students,
            "student_groups": groups,
            "todos": todos,
            "attendance": attendance,
            "exams": exams,
            "scores": scores,
            "kg_nodes": kg_nodes,
            "kg_edges": kg_edges,
        }
        blob = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        return send_file(
            io.BytesIO(blob),
            mimetype="application/json; charset=utf-8",
            as_attachment=True,
            download_name="教师助手-数据备份.json",
        )

    # -----------------------------
    # 仪表盘（聚合统计：不写死）
    # -----------------------------
    @app.get("/api/dashboard/summary")
    def dashboard_summary():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        today = date.today().isoformat()
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(1) AS c FROM students WHERE user_id = ?", (uid,))
            student_count = int(cur.fetchone()["c"])

            cur.execute(
                "SELECT COUNT(1) AS c FROM attendance WHERE user_id = ? AND day = ? AND status != '出勤'",
                (uid, today),
            )
            today_abnormal = int(cur.fetchone()["c"])

            cur.execute(
                "SELECT COUNT(1) AS c FROM todos WHERE user_id = ? AND completed = 0",
                (uid,),
            )
            todo_pending = int(cur.fetchone()["c"])

            # 今日出勤率：默认“出勤”，因此以 attendance 明细为准；没有记录时按 100%（全员默认出勤）
            cur.execute(
                "SELECT COUNT(1) AS c FROM attendance WHERE user_id = ? AND day = ?",
                (uid, today),
            )
            attendance_rows = int(cur.fetchone()["c"])
            if student_count == 0:
                attendance_rate = 0
            else:
                if attendance_rows == 0:
                    attendance_rate = 1.0
                else:
                    cur.execute(
                        "SELECT COUNT(1) AS c FROM attendance WHERE user_id = ? AND day = ? AND status = '出勤'",
                        (uid, today),
                    )
                    present = int(cur.fetchone()["c"])
                    attendance_rate = present / max(student_count, 1)

            # 成绩项数量（用于展示/后续趋势图入口）
            cur.execute("SELECT COUNT(1) AS c FROM scores WHERE user_id = ?", (uid,))
            score_count = int(cur.fetchone()["c"])
        finally:
            conn.close()

        return ok(
            {
                "student_count": student_count,
                "today_attendance_rate": round(attendance_rate * 100, 2),
                "today_abnormal_count": today_abnormal,
                "todo_pending": todo_pending,
                "score_count": score_count,
            }
        )

    # -----------------------------
    # 学生管理（含 Excel 模板/导入/导出）
    # -----------------------------
    @app.get("/api/students")
    def list_students():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        q = (request.args.get("q") or "").strip()
        gender = (request.args.get("gender") or "").strip()
        group_id = (request.args.get("group_id") or "").strip()

        where = ["s.user_id = ?"]
        params: list[Any] = [uid]
        if q:
            where.append("(s.name LIKE ? OR s.student_no LIKE ?)")
            params.extend([f"%{q}%", f"%{q}%"])
        if gender:
            where.append("s.gender = ?")
            params.append(gender)
        if group_id:
            where.append("s.group_id = ?")
            params.append(int(group_id))

        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT s.id, s.name, s.student_no, s.gender, s.contact, s.parent_name, s.parent_phone,
                       s.group_id, g.name AS group_name, s.created_at
                FROM students s
                JOIN student_groups g ON g.id = s.group_id
                WHERE {' AND '.join(where)}
                ORDER BY s.id DESC
                """,
                params,
            )
            items = [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()
        return ok({"items": items})

    @app.post("/api/students")
    def create_student():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        payload = request.get_json(silent=True) or {}
        name = (payload.get("name") or "").strip()
        student_no = (payload.get("student_no") or "").strip()
        gender = (payload.get("gender") or "").strip()  # 男/女/未知
        contact = (payload.get("contact") or "").strip()
        parent_name = (payload.get("parent_name") or "").strip()
        parent_phone = (payload.get("parent_phone") or "").strip()
        group_id = payload.get("group_id")

        if not name:
            return fail("请输入学生姓名", 400)
        if not student_no:
            return fail("请输入学号", 400)
        if not group_id:
            return fail("请选择班级", 400)
        if gender not in ("男", "女", "未知", ""):
            return fail("性别不合法", 400)

        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO students (user_id, name, student_no, gender, contact, parent_name, parent_phone, group_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    uid,
                    name,
                    student_no,
                    gender or "未知",
                    contact,
                    parent_name,
                    parent_phone,
                    int(group_id),
                    datetime.utcnow().isoformat(timespec="seconds") + "Z",
                ),
            )
            conn.commit()
            sid = cur.lastrowid
        except sqlite3.IntegrityError:
            return fail("该班级下学号已存在", 409)
        finally:
            conn.close()

        return ok({"id": sid})

    @app.put("/api/students/<int:student_id>")
    def update_student(student_id: int):
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        payload = request.get_json(silent=True) or {}
        fields = {}
        for k in ["name", "student_no", "gender", "contact", "parent_name", "parent_phone"]:
            if k in payload:
                fields[k] = (payload.get(k) or "").strip()
        if "group_id" in payload:
            fields["group_id"] = payload.get("group_id")
        if not fields:
            return ok({"message": "无需更新"})
        if "gender" in fields and fields["gender"] not in ("男", "女", "未知", ""):
            return fail("性别不合法", 400)

        sets = []
        params: list[Any] = []
        for k, v in fields.items():
            sets.append(f"{k} = ?")
            if k == "group_id":
                params.append(int(v) if v else None)
            else:
                params.append(v)
        params.extend([uid, student_id])
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                f"UPDATE students SET {', '.join(sets)} WHERE user_id = ? AND id = ?",
                params,
            )
            conn.commit()
        except sqlite3.IntegrityError:
            return fail("该班级下学号已存在", 409)
        finally:
            conn.close()
        return ok({"message": "保存成功"})

    @app.delete("/api/students/<int:student_id>")
    def delete_student(student_id: int):
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute("DELETE FROM students WHERE user_id = ? AND id = ?", (uid, student_id))
            conn.commit()
        finally:
            conn.close()
        return ok({"message": "删除成功"})

    @app.post("/api/students/batch-delete")
    def batch_delete_students():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        payload = request.get_json(silent=True) or {}
        ids = payload.get("ids") or []
        if not isinstance(ids, list) or not ids:
            return fail("请选择要删除的学生", 400)
        ids = [int(x) for x in ids]
        placeholders = ",".join(["?"] * len(ids))
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(f"DELETE FROM students WHERE user_id = ? AND id IN ({placeholders})", [uid, *ids])
            conn.commit()
        finally:
            conn.close()
        return ok({"message": "批量删除成功"})

    @app.get("/api/students/template")
    def students_template():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        wb = Workbook()
        ws = wb.active
        ws.title = "学生信息"
        headers = ["姓名", "学号", "班级", "性别(男/女/未知)", "联系方式", "家长姓名", "家长联系方式"]
        ws.append(headers)
        ws.append(["张三", "1", "一班", "男", "13800000000", "张父", "13900000000"])
        ws.append(["李四", "2", "一班", "女", "13700000000", "李母", "13600000000"])

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return send_file(
            buf,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name="学生管理模板.xlsx",
        )

    @app.post("/api/students/generate-sample")
    def generate_sample_students():
        """生成示例学生数据写入数据库：2 个班级，每班不少于 30 人，前端直接展示"""
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        import random
        surnames = list("王李张刘陈杨黄赵周吴徐孙马朱胡郭何林罗高郑梁谢宋唐许韩邓冯曹彭曾程蔡袁卢余潘杜戴夏钟汪田任姜范方石姚谭廖邹熊金陆郝孔白崔康毛邱秦江阎薛段雷侯龙叶黎史陶")
        given_male = list("浩然宇轩子轩俊熙宇航博文天佑明轩子涵俊豪志远浩宇俊杰文博建辉俊毅睿渊梓轩子豪俊楠明哲俊贤博涛")
        given_female = list("欣怡子萱梓萱语嫣雨萱思涵紫涵佳怡梦琪雅琪诗涵晨曦欣妍梓涵梦瑶诗雅雪怡雅婷雨涵思妍梦婷")
        classes = [("一班", 32), ("二班", 35)]
        conn = db()
        try:
            cur = conn.cursor()
            all_names: set[str] = set()
            created = 0
            for class_name, n in classes:
                cur.execute("SELECT id FROM student_groups WHERE user_id = ? AND name = ?", (uid, class_name))
                gr = cur.fetchone()
                if gr:
                    gid = int(gr["id"])
                else:
                    cur.execute(
                        "INSERT INTO student_groups (user_id, name, created_at) VALUES (?, ?, ?)",
                        (uid, class_name, datetime.utcnow().isoformat(timespec="seconds") + "Z"),
                    )
                    gid = cur.lastrowid
                for i in range(1, n + 1):
                    is_female = random.random() < 0.5
                    gn = given_female if is_female else given_male
                    for _ in range(50):
                        name = random.choice(surnames) + random.choice(gn) + random.choice(gn)
                        if name not in all_names:
                            all_names.add(name)
                            break
                    else:
                        name = f"学生{i}_{class_name}"
                    gender = "女" if is_female else "男"
                    phone = f"1{random.randint(3,9)}{random.randint(100000000,999999999)}"
                    parent_phone = f"1{random.randint(3,9)}{random.randint(100000000,999999999)}"
                    parent_name = random.choice(surnames) + ("爸" if gender == "男" else "妈")
                    try:
                        cur.execute(
                            """INSERT INTO students (user_id, name, student_no, gender, contact, parent_name, parent_phone, group_id, created_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                            (uid, name, str(i), gender or "未知", phone, parent_name, parent_phone, gid, datetime.utcnow().isoformat(timespec="seconds") + "Z"),
                        )
                        created += 1
                    except sqlite3.IntegrityError:
                        pass
            conn.commit()
        finally:
            conn.close()
        return ok({"created": created, "message": f"已生成 {created} 名示例学生"})

    @app.post("/api/students/import")
    def import_students_excel():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        if "file" not in request.files:
            return fail("请上传 Excel 文件", 400)
        f = request.files["file"]
        if not f.filename:
            return fail("请上传 Excel 文件", 400)

        try:
            wb = load_workbook(filename=io.BytesIO(f.read()))
            ws = wb.active
        except Exception:
            return fail("Excel 解析失败，请确认文件格式正确", 400)

        rows = list(ws.iter_rows(values_only=True))
        if not rows or len(rows) < 2:
            return fail("Excel 内容为空", 400)

        header = [str(x or "").strip() for x in rows[0]]
        idx = {name: header.index(name) for name in header}
        need = ["姓名", "学号", "班级"]
        for n in need:
            if n not in idx:
                return fail(f"Excel 缺少列：{n}（班级由老师自定义，如：一班、二班）", 400)

        def _cell(row, key):
            i = idx.get(key, -1)
            if i < 0 or i >= len(row):
                return None
            v = row[i]
            if v is None:
                return ""
            if isinstance(v, (int, float)) and key == "学号":
                return str(int(v))
            return str(v).strip()

        conn = db()
        try:
            cur = conn.cursor()
            created = 0
            skipped = 0
            errors: list[str] = []

            for i, r in enumerate(rows[1:], start=2):
                r = tuple(r) if hasattr(r, "__iter__") and not isinstance(r, (str, dict)) else (r,)
                name = _cell(r, "姓名")
                student_no = _cell(r, "学号")
                group_name = _cell(r, "班级")
                gender = _cell(r, "性别(男/女/未知)") if "性别(男/女/未知)" in idx else ""
                contact = _cell(r, "联系方式") if "联系方式" in idx else ""
                parent_name = _cell(r, "家长姓名") if "家长姓名" in idx else ""
                parent_phone = _cell(r, "家长联系方式") if "家长联系方式" in idx else ""

                if not name or not student_no:
                    skipped += 1
                    continue
                if not group_name:
                    errors.append(f"第 {i} 行：班级不能为空")
                    continue
                if gender and gender not in ("男", "女", "未知"):
                    gender = "未知"

                # 班级：有则用，无则创建（老师自定义名称）
                cur.execute("SELECT id FROM student_groups WHERE user_id = ? AND name = ?", (uid, group_name))
                gr = cur.fetchone()
                if gr:
                    gid = int(gr["id"])
                else:
                    cur.execute(
                        "INSERT INTO student_groups (user_id, name, created_at) VALUES (?, ?, ?)",
                        (uid, group_name, datetime.utcnow().isoformat(timespec="seconds") + "Z"),
                    )
                    gid = cur.lastrowid

                try:
                    cur.execute(
                        """
                        INSERT INTO students (user_id, name, student_no, gender, contact, parent_name, parent_phone, group_id, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            uid,
                            name,
                            student_no,
                            gender or "未知",
                            contact,
                            parent_name,
                            parent_phone,
                            gid,
                            datetime.utcnow().isoformat(timespec="seconds") + "Z",
                        ),
                    )
                    created += 1
                except sqlite3.IntegrityError:
                    errors.append(f"第 {i} 行：该班级下学号重复（{student_no}）")
            conn.commit()
        finally:
            conn.close()

        return ok({"created": created, "skipped": skipped, "errors": errors})

    @app.get("/api/students/export")
    def export_students_excel():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT s.name, s.student_no, s.gender, s.contact, s.parent_name, s.parent_phone, g.name AS group_name
                FROM students s
                JOIN student_groups g ON g.id = s.group_id
                WHERE s.user_id = ?
                ORDER BY s.id ASC
                """,
                (uid,),
            )
            rows = cur.fetchall()
        finally:
            conn.close()

        wb = Workbook()
        ws = wb.active
        ws.title = "学生信息"
        ws.append(["姓名", "学号", "班级", "性别", "联系方式", "家长姓名", "家长联系方式"])
        for r in rows:
            ws.append([r["name"], r["student_no"], r["group_name"], r["gender"], r["contact"], r["parent_name"], r["parent_phone"]])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return send_file(
            buf,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name="学生信息导出.xlsx",
        )

    # 分组
    @app.get("/api/student-groups")
    def list_groups():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute("SELECT id, name, created_at FROM student_groups WHERE user_id = ? ORDER BY id DESC", (uid,))
            items = [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()
        return ok({"items": items})

    @app.post("/api/student-groups")
    def create_group():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        payload = request.get_json(silent=True) or {}
        name = (payload.get("name") or "").strip()
        if not name:
            return fail("请输入班级名称", 400)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO student_groups (user_id, name, created_at) VALUES (?, ?, ?)",
                (uid, name, datetime.utcnow().isoformat(timespec="seconds") + "Z"),
            )
            conn.commit()
            gid = cur.lastrowid
        except sqlite3.IntegrityError:
            return fail("班级名称已存在", 409)
        finally:
            conn.close()
        return ok({"id": gid})

    @app.delete("/api/student-groups/<int:group_id>")
    def delete_group(group_id: int):
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(1) AS c FROM students WHERE user_id = ? AND group_id = ?", (uid, group_id))
            if int(cur.fetchone()["c"]) > 0:
                return fail("该班级下尚有学生，请先删除或移出学生后再删除班级", 400)
            cur.execute("DELETE FROM student_groups WHERE user_id = ? AND id = ?", (uid, group_id))
            conn.commit()
        finally:
            conn.close()
        return ok({"message": "删除成功"})

    # -----------------------------
    # 考勤（默认出勤；只记录非出勤或显式记录）
    # -----------------------------
    @app.get("/api/attendance")
    def list_attendance():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        day = (request.args.get("day") or date.today().isoformat()).strip()
        group_id = (request.args.get("group_id") or "").strip()
        conn = db()
        try:
            cur = conn.cursor()
            if group_id:
                cur.execute(
                    """SELECT s.id, s.name, s.student_no, s.group_id, g.name AS group_name
                    FROM students s
                    JOIN student_groups g ON g.id = s.group_id
                    WHERE s.user_id = ? AND s.group_id = ?
                    ORDER BY s.id ASC""",
                    (uid, int(group_id)),
                )
            else:
                cur.execute(
                    """SELECT s.id, s.name, s.student_no, s.group_id, g.name AS group_name
                    FROM students s
                    JOIN student_groups g ON g.id = s.group_id
                    WHERE s.user_id = ?
                    ORDER BY g.name ASC, s.id ASC""",
                    (uid,),
                )
            students = [dict(r) for r in cur.fetchall()]
            cur.execute("SELECT student_id, status FROM attendance WHERE user_id = ? AND day = ?", (uid, day))
            m = {r["student_id"]: r["status"] for r in cur.fetchall()}
        finally:
            conn.close()
        # 默认出勤：没有记录时视为“出勤”
        for s in students:
            s["status"] = m.get(s["id"], "出勤")
        return ok({"day": day, "items": students})

    @app.post("/api/attendance/mark")
    def mark_attendance():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        payload = request.get_json(silent=True) or {}
        day = (payload.get("day") or date.today().isoformat()).strip()
        items = payload.get("items") or []
        if not isinstance(items, list) or not items:
            return fail("请选择要标记的学生", 400)
        allowed = {"出勤", "迟到", "早退", "请假", "旷课"}
        conn = db()
        try:
            cur = conn.cursor()
            for it in items:
                sid = int(it.get("student_id") or 0)
                status = (it.get("status") or "").strip()
                if sid <= 0 or status not in allowed:
                    continue
                # 设为出勤：删除记录（回归默认）
                if status == "出勤":
                    cur.execute("DELETE FROM attendance WHERE user_id = ? AND day = ? AND student_id = ?", (uid, day, sid))
                else:
                    cur.execute(
                        """
                        INSERT INTO attendance (user_id, day, student_id, status, created_at)
                        VALUES (?, ?, ?, ?, ?)
                        ON CONFLICT(user_id, day, student_id) DO UPDATE SET status = excluded.status
                        """,
                        (uid, day, sid, status, datetime.utcnow().isoformat(timespec="seconds") + "Z"),
                    )
            conn.commit()
        finally:
            conn.close()
        return ok({"message": "保存成功"})

    @app.get("/api/attendance/stats")
    def attendance_stats():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        # period: day/week/month
        period = (request.args.get("period") or "week").strip()
        base_day = (request.args.get("day") or date.today().isoformat()).strip()
        try:
            d0 = date.fromisoformat(base_day)
        except Exception:
            return fail("日期格式不正确", 400)

        if period == "day":
            start = d0
            end = d0
        elif period == "month":
            start = d0.replace(day=1)
            # next month - 1 day
            next_month = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
            end = next_month - timedelta(days=1)
        else:
            # week
            start = d0 - timedelta(days=d0.weekday())
            end = start + timedelta(days=6)

        conn = db()
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(1) AS c FROM students WHERE user_id = ?", (uid,))
            n = int(cur.fetchone()["c"])
            days = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
            series = []
            for day in days:
                if n == 0:
                    series.append({"day": day, "rate": 0})
                    continue
                cur.execute("SELECT COUNT(1) AS c FROM attendance WHERE user_id = ? AND day = ?", (uid, day))
                rows = int(cur.fetchone()["c"])
                if rows == 0:
                    series.append({"day": day, "rate": 100.0})
                else:
                    cur.execute(
                        "SELECT COUNT(1) AS c FROM attendance WHERE user_id = ? AND day = ? AND status = '出勤'",
                        (uid, day),
                    )
                    present = int(cur.fetchone()["c"])
                    series.append({"day": day, "rate": round(present / max(n, 1) * 100, 2)})
        finally:
            conn.close()
        return ok({"start": start.isoformat(), "end": end.isoformat(), "series": series})

    @app.get("/api/attendance/export")
    def export_attendance_excel():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        day = (request.args.get("day") or date.today().isoformat()).strip()
        group_id = (request.args.get("group_id") or "").strip()
        conn = db()
        try:
            cur = conn.cursor()
            if group_id:
                cur.execute(
                    """SELECT s.id, s.name, s.student_no, g.name AS group_name
                    FROM students s
                    JOIN student_groups g ON g.id = s.group_id
                    WHERE s.user_id = ? AND s.group_id = ?
                    ORDER BY s.id ASC""",
                    (uid, int(group_id)),
                )
            else:
                cur.execute(
                    """SELECT s.id, s.name, s.student_no, g.name AS group_name
                    FROM students s
                    JOIN student_groups g ON g.id = s.group_id
                    WHERE s.user_id = ?
                    ORDER BY g.name ASC, s.id ASC""",
                    (uid,),
                )
            students = cur.fetchall()
            cur.execute("SELECT student_id, status FROM attendance WHERE user_id = ? AND day = ?", (uid, day))
            m = {r["student_id"]: r["status"] for r in cur.fetchall()}
        finally:
            conn.close()
        wb = Workbook()
        ws = wb.active
        ws.title = "考勤"
        ws.append(["日期", "班级", "姓名", "学号", "状态"])
        for s in students:
            ws.append([day, s["group_name"], s["name"], s["student_no"], m.get(s["id"], "出勤")])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return send_file(
            buf,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name="考勤管理模板.xlsx",
        )

    # -----------------------------
    # 成绩（考试/分数/统计/模板）
    # -----------------------------
    @app.get("/api/exams")
    def list_exams():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute("SELECT id, name, subject, exam_date, created_at FROM exams WHERE user_id = ? ORDER BY id DESC", (uid,))
            items = [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()
        return ok({"items": items})

    @app.post("/api/exams")
    def create_exam():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        payload = request.get_json(silent=True) or {}
        name = (payload.get("name") or "").strip()
        subject = (payload.get("subject") or "").strip()
        exam_date = (payload.get("exam_date") or date.today().isoformat()).strip()
        if not name:
            return fail("请输入考试名称", 400)
        if not subject:
            return fail("请选择科目", 400)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO exams (user_id, name, subject, exam_date, created_at) VALUES (?, ?, ?, ?, ?)",
                (uid, name, subject, exam_date, datetime.utcnow().isoformat(timespec="seconds") + "Z"),
            )
            conn.commit()
            eid = cur.lastrowid
        finally:
            conn.close()
        return ok({"id": eid})

    @app.get("/api/scores")
    def list_scores():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        exam_id = (request.args.get("exam_id") or "").strip()
        group_id = (request.args.get("group_id") or "").strip()
        student_q = (request.args.get("q") or "").strip()
        where = ["sc.user_id = ?"]
        params: list[Any] = [uid]
        if exam_id:
            where.append("sc.exam_id = ?")
            params.append(int(exam_id))
        if group_id:
            where.append("st.group_id = ?")
            params.append(int(group_id))
        if student_q:
            where.append("(st.name LIKE ? OR st.student_no LIKE ?)")
            params.extend([f"%{student_q}%", f"%{student_q}%"])
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT sc.id, sc.exam_id, ex.name AS exam_name, ex.subject, ex.exam_date,
                       sc.student_id, st.name AS student_name, st.student_no, st.group_id,
                       g.name AS group_name, sc.score, sc.created_at
                FROM scores sc
                JOIN exams ex ON ex.id = sc.exam_id
                JOIN students st ON st.id = sc.student_id
                LEFT JOIN student_groups g ON g.id = st.group_id
                WHERE {' AND '.join(where)}
                ORDER BY sc.id DESC
                """,
                params,
            )
            items = [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()
        return ok({"items": items})

    @app.post("/api/scores")
    def upsert_score():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        payload = request.get_json(silent=True) or {}
        exam_id = int(payload.get("exam_id") or 0)
        student_id = int(payload.get("student_id") or 0)
        score = payload.get("score")
        if exam_id <= 0 or student_id <= 0:
            return fail("请选择学生与考试", 400)
        try:
            score_f = float(score)
        except Exception:
            return fail("请输入正确的分数", 400)
        if score_f < 0 or score_f > 150:
            return fail("分数范围不正确", 400)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO scores (user_id, exam_id, student_id, score, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id, exam_id, student_id) DO UPDATE SET score = excluded.score
                """,
                (uid, exam_id, student_id, score_f, datetime.utcnow().isoformat(timespec="seconds") + "Z"),
            )
            conn.commit()
        finally:
            conn.close()
        return ok({"message": "保存成功"})

    @app.get("/api/scores/template")
    def scores_template():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        wb = Workbook()
        ws = wb.active
        ws.title = "成绩导入"
        ws.append(["考试名称", "科目", "考试日期(YYYY-MM-DD)", "班级", "学号", "姓名", "分数"])
        ws.append(["期中考试", "数学", date.today().isoformat(), "一班", "1", "张三", 98])
        # 将日期、学号列设为文本格式，防止 Excel 自动转换导致导入异常
        for row in ws.iter_rows(min_row=2, min_col=3, max_col=4):
            for cell in row:
                cell.number_format = "@"
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return send_file(
            buf,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name="成绩管理模板.xlsx",
        )

    @app.post("/api/scores/import")
    def import_scores_excel():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        if "file" not in request.files:
            return fail("请上传 Excel 文件", 400)
        f = request.files["file"]
        if not f.filename:
            return fail("请上传 Excel 文件", 400)
        try:
            wb = load_workbook(filename=io.BytesIO(f.read()))
            ws = wb.active
        except Exception:
            return fail("Excel 解析失败，请确认文件格式正确", 400)
        rows = list(ws.iter_rows(values_only=True))
        if not rows or len(rows) < 2:
            return fail("Excel 内容为空", 400)

        header = [str(x or "").strip() for x in rows[0]]
        need = ["考试名称", "科目", "考试日期(YYYY-MM-DD)", "班级", "学号", "分数"]
        for n in need:
            if n not in header:
                return fail(f"Excel 缺少列：{n}", 400)
        idx = {h: header.index(h) for h in header}

        def _cell(row: tuple, key: str):
            i = idx.get(key, -1)
            if i < 0 or i >= len(row):
                return None
            return row[i]

        def _norm_date(v) -> str:
            """Excel 可能将日期存为 datetime，需统一为 YYYY-MM-DD"""
            if v is None:
                return ""
            if isinstance(v, datetime):
                return v.strftime("%Y-%m-%d")
            if isinstance(v, date):
                return v.strftime("%Y-%m-%d")
            s = str(v).strip()
            if not s:
                return ""
            # 兼容 "2025-03-17 00:00:00" 等形式
            if " " in s:
                s = s.split(" ")[0]
            return s[:10] if len(s) >= 10 else s

        def _norm_student_no(v) -> str:
            """Excel 可能将学号转为数字，避免 20260001.0"""
            if v is None:
                return ""
            if isinstance(v, (int, float)):
                return str(int(v))
            return str(v).strip()

        conn = db()
        try:
            cur = conn.cursor()
            created = 0
            skipped = 0
            errors: list[str] = []
            for i, r in enumerate(rows[1:], start=2):
                r = tuple(r) if hasattr(r, "__iter__") and not isinstance(r, (str, dict)) else (r,)
                exam_name = str(_cell(r, "考试名称") or "").strip()
                subject = str(_cell(r, "科目") or "").strip()
                exam_date = _norm_date(_cell(r, "考试日期(YYYY-MM-DD)"))
                student_no = _norm_student_no(_cell(r, "学号"))
                score = _cell(r, "分数")
                if not exam_name or not subject or not exam_date or not student_no:
                    skipped += 1
                    continue
                try:
                    score_f = float(score)
                except (TypeError, ValueError):
                    errors.append(f"第 {i} 行：分数不正确")
                    continue
                # student：按班级+学号定位
                group_name = str(_cell(r, "班级") or "").strip()
                if not group_name:
                    errors.append(f"第 {i} 行：班级不能为空")
                    continue
                cur.execute("SELECT id, name FROM student_groups WHERE user_id = ? AND name = ?", (uid, group_name))
                gr = cur.fetchone()
                if gr is None:
                    errors.append(f"第 {i} 行：班级不存在（{group_name}）")
                    continue
                gid = int(gr["id"])
                cur.execute("SELECT id, name FROM students WHERE user_id = ? AND group_id = ? AND student_no = ?", (uid, gid, student_no))
                st = cur.fetchone()
                if st is None:
                    errors.append(f"第 {i} 行：该班级下学号不存在（{student_no}）")
                    continue
                student_id = int(st["id"])
                # exam upsert (按 user_id+name+subject+date 唯一)
                cur.execute(
                    "SELECT id FROM exams WHERE user_id = ? AND name = ? AND subject = ? AND exam_date = ?",
                    (uid, exam_name, subject, exam_date),
                )
                ex = cur.fetchone()
                if ex is None:
                    cur.execute(
                        "INSERT INTO exams (user_id, name, subject, exam_date, created_at) VALUES (?, ?, ?, ?, ?)",
                        (uid, exam_name, subject, exam_date, datetime.utcnow().isoformat(timespec="seconds") + "Z"),
                    )
                    exam_id = cur.lastrowid
                else:
                    exam_id = int(ex["id"])
                cur.execute(
                    """
                    INSERT INTO scores (user_id, exam_id, student_id, score, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(user_id, exam_id, student_id) DO UPDATE SET score = excluded.score
                    """,
                    (uid, exam_id, student_id, score_f, datetime.utcnow().isoformat(timespec="seconds") + "Z"),
                )
                created += 1
            conn.commit()
        finally:
            conn.close()
        return ok({"created": created, "skipped": skipped, "errors": errors})

    @app.get("/api/scores/stats")
    def score_stats():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        exam_id = int(request.args.get("exam_id") or 0)
        if exam_id <= 0:
            return fail("请选择考试", 400)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute("SELECT score FROM scores WHERE user_id = ? AND exam_id = ?", (uid, exam_id))
            scores = [float(r["score"]) for r in cur.fetchall()]
        finally:
            conn.close()
        if not scores:
            return ok(
                {
                    "count": 0,
                    "avg": 0,
                    "max": 0,
                    "min": 0,
                    "pass_rate": 0,
                    "distribution": [],
                }
            )
        avg = sum(scores) / len(scores)
        mx = max(scores)
        mn = min(scores)
        pass_rate = len([s for s in scores if s >= 60]) / len(scores) * 100
        # 分数段：0-60, 60-80, 80-100, 100-150
        buckets = [("0-60", 0), ("60-80", 0), ("80-100", 0), ("100-150", 0)]
        for s in scores:
            if s < 60:
                buckets[0] = (buckets[0][0], buckets[0][1] + 1)
            elif s < 80:
                buckets[1] = (buckets[1][0], buckets[1][1] + 1)
            elif s < 100:
                buckets[2] = (buckets[2][0], buckets[2][1] + 1)
            else:
                buckets[3] = (buckets[3][0], buckets[3][1] + 1)
        distribution = [{"range": k, "count": v} for k, v in buckets]
        return ok(
            {
                "count": len(scores),
                "avg": round(avg, 2),
                "max": mx,
                "min": mn,
                "pass_rate": round(pass_rate, 2),
                "distribution": distribution,
            }
        )

    # -----------------------------
    # 日历代办
    # -----------------------------
    @app.get("/api/todos")
    def list_todos():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        day = (request.args.get("day") or "").strip()  # 可为空：返回所有
        start_date = (request.args.get("start_date") or "").strip()
        end_date = (request.args.get("end_date") or "").strip()
        completed = request.args.get("completed")
        where = ["user_id = ?"]
        params: list[Any] = [uid]
        if day:
            where.append("substr(due_at, 1, 10) = ?")
            params.append(day)
        elif start_date and end_date:
            where.append("substr(due_at, 1, 10) BETWEEN ? AND ?")
            params.extend([start_date, end_date])
        if completed in ("0", "1"):
            where.append("completed = ?")
            params.append(int(completed))
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT id, title, description, due_at, remind, completed, created_at
                FROM todos
                WHERE {' AND '.join(where)}
                ORDER BY due_at ASC
                """,
                params,
            )
            items = [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()
        return ok({"items": items})

    @app.post("/api/todos")
    def create_todo():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        payload = request.get_json(silent=True) or {}
        title = (payload.get("title") or "").strip()
        description = (payload.get("description") or "").strip()
        due_at = (payload.get("due_at") or "").strip()  # ISO 或 yyyy-mm-dd HH:MM
        remind = bool(payload.get("remind"))
        if not title:
            return fail("请输入待办标题", 400)
        if not due_at:
            return fail("请选择到期时间", 400)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO todos (user_id, title, description, due_at, remind, completed, created_at)
                VALUES (?, ?, ?, ?, ?, 0, ?)
                """,
                (uid, title, description, due_at, 1 if remind else 0, datetime.utcnow().isoformat(timespec="seconds") + "Z"),
            )
            conn.commit()
            tid = cur.lastrowid
        finally:
            conn.close()
        return ok({"id": tid})

    @app.put("/api/todos/<int:todo_id>")
    def update_todo(todo_id: int):
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        payload = request.get_json(silent=True) or {}
        fields = {}
        for k in ["title", "description", "due_at"]:
            if k in payload:
                fields[k] = (payload.get(k) or "").strip()
        if "remind" in payload:
            fields["remind"] = 1 if bool(payload.get("remind")) else 0
        if "completed" in payload:
            fields["completed"] = 1 if bool(payload.get("completed")) else 0
        if not fields:
            return ok({"message": "无需更新"})
        sets = []
        params: list[Any] = []
        for k, v in fields.items():
            sets.append(f"{k} = ?")
            params.append(v)
        params.extend([uid, todo_id])
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(f"UPDATE todos SET {', '.join(sets)} WHERE user_id = ? AND id = ?", params)
            conn.commit()
        finally:
            conn.close()
        return ok({"message": "保存成功"})

    @app.delete("/api/todos/<int:todo_id>")
    def delete_todo(todo_id: int):
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute("DELETE FROM todos WHERE user_id = ? AND id = ?", (uid, todo_id))
            conn.commit()
        finally:
            conn.close()
        return ok({"message": "删除成功"})

    @app.get("/api/todos/export")
    def export_todos_excel():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute("SELECT title, description, due_at, remind, completed, created_at FROM todos WHERE user_id = ? ORDER BY due_at ASC", (uid,))
            rows = cur.fetchall()
        finally:
            conn.close()
        wb = Workbook()
        ws = wb.active
        ws.title = "待办"
        ws.append(["标题", "描述", "到期时间", "是否提醒", "是否完成", "创建时间"])
        for r in rows:
            ws.append([r["title"], r["description"], r["due_at"], "是" if r["remind"] else "否", "是" if r["completed"] else "否", r["created_at"]])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return send_file(
            buf,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name="待办导出.xlsx",
        )

    @app.get("/api/todos/due-soon")
    def todos_due_soon():
        # 用于前端轮询：返回未来 N 分钟内需要提醒且未完成的待办
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        minutes = int(request.args.get("minutes") or 3)
        now = datetime.now()
        end = now + timedelta(minutes=minutes)
        # 这里 due_at 允许存字符串（demo），用前端统一格式写入 "YYYY-MM-DD HH:MM"
        fmt = "%Y-%m-%d %H:%M"
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT id, title, due_at FROM todos WHERE user_id = ? AND remind = 1 AND completed = 0",
                (uid,),
            )
            items = []
            for r in cur.fetchall():
                try:
                    due = datetime.strptime(str(r["due_at"])[:16], fmt)
                except Exception:
                    continue
                if now <= due <= end:
                    items.append({"id": r["id"], "title": r["title"], "due_at": r["due_at"]})
        finally:
            conn.close()
        return ok({"items": items})

    # -----------------------------
    # AI 教学助手（Demo：本地模板生成，可后续接入外部LLM）
    # -----------------------------
    @app.get("/api/ai/tools")
    def ai_tools():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        tools = [
            {"key": "lesson_plan", "name": "教案生成"},
            {"key": "speech", "name": "讲稿生成"},
            {"key": "ppt_outline", "name": "PPT 大纲"},
            {"key": "class_meeting", "name": "班会方案"},
            {"key": "teaching_plan", "name": "教学计划"},
        ]
        return ok({"items": tools})

    @app.post("/api/ai/generate")
    def ai_generate():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        payload = request.get_json(silent=True) or {}
        tool = (payload.get("tool") or "").strip()
        prompt = (payload.get("prompt") or "").strip()
        params = payload.get("params") or {}
        if not tool:
            return fail("请选择 AI 工具", 400)
        if not prompt:
            return fail("请输入生成参数或需求", 400)
        # Demo：不同 tool 对应不同中文 prompt 模板
        content = generate_ai_content(tool, prompt, params)
        # 保存对话记录
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO ai_messages (user_id, tool, prompt, content, created_at) VALUES (?, ?, ?, ?, ?)",
                (uid, tool, prompt, content, datetime.utcnow().isoformat(timespec="seconds") + "Z"),
            )
            conn.commit()
        finally:
            conn.close()
        return ok({"content": content})

    @app.get("/api/ai/history")
    def ai_history():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        tool = (request.args.get("tool") or "").strip()
        conn = db()
        try:
            cur = conn.cursor()
            if tool:
                cur.execute(
                    "SELECT id, tool, prompt, content, created_at FROM ai_messages WHERE user_id = ? AND tool = ? ORDER BY id DESC LIMIT 50",
                    (uid, tool),
                )
            else:
                cur.execute(
                    "SELECT id, tool, prompt, content, created_at FROM ai_messages WHERE user_id = ? ORDER BY id DESC LIMIT 50",
                    (uid,),
                )
            items = [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()
        return ok({"items": items})

    # -----------------------------
    # 知识图谱（PDF/图片上传、解析、节点/关系、可视化数据）
    # -----------------------------
    UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "uploads")
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    @app.get("/api/kg/graph")
    def kg_graph():
        """返回力导向图所需节点与边（含搜索/关联）"""
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        q = (request.args.get("q") or "").strip()
        highlight_id = request.args.get("highlight_id")  # 关联凸显：高亮该节点及其邻居

        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT id, name, chapter, definition, examples, notes, created_at FROM kg_nodes WHERE user_id = ? ORDER BY id",
                (uid,),
            )
            rows = cur.fetchall()
            cur.execute(
                "SELECT id, from_id, to_id, rel_type FROM kg_edges WHERE user_id = ?",
                (uid,),
            )
            edges = [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()

        nodes = []
        for r in rows:
            d = dict(r)
            if q and q.lower() not in (d.get("name") or "").lower():
                continue
            nodes.append(d)

        if highlight_id:
            hid = int(highlight_id)
            nids = {n["id"] for n in nodes}
            connected = {hid}
            for e in edges:
                if e["from_id"] == hid or e["to_id"] == hid:
                    connected.add(e["from_id"])
                    connected.add(e["to_id"])
            for n in nodes:
                n["highlight"] = 1 if n["id"] in connected else 0

        return ok({"nodes": nodes, "edges": edges})

    @app.get("/api/kg/node/<int:node_id>")
    def kg_node_detail(node_id: int):
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                "SELECT id, name, chapter, definition, examples, notes, created_at FROM kg_nodes WHERE user_id = ? AND id = ?",
                (uid, node_id),
            )
            row = cur.fetchone()
        finally:
            conn.close()
        if row is None:
            return fail("节点不存在", 404)
        return ok(dict(row))

    @app.post("/api/kg/nodes")
    def kg_create_node():
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        payload = request.get_json(silent=True) or {}
        name = (payload.get("name") or "").strip()
        chapter = (payload.get("chapter") or "").strip()
        definition = (payload.get("definition") or "").strip()
        examples = (payload.get("examples") or "").strip()
        notes = (payload.get("notes") or "").strip()
        if not name:
            return fail("请输入知识点名称", 400)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO kg_nodes (user_id, name, chapter, definition, examples, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (uid, name, chapter, definition, examples, notes, datetime.utcnow().isoformat(timespec="seconds") + "Z"),
            )
            conn.commit()
            nid = cur.lastrowid
        finally:
            conn.close()
        return ok({"id": nid})

    @app.post("/api/kg/nodes/batch-delete")
    def kg_batch_delete_nodes():
        """批量删除知识点节点"""
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        payload = request.get_json(silent=True) or {}
        ids = payload.get("ids") or []
        if not isinstance(ids, list) or not ids:
            return fail("请选择要删除的节点", 400)
        ids = [int(x) for x in ids]
        placeholders = ",".join(["?"] * len(ids))
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(f"DELETE FROM kg_nodes WHERE user_id = ? AND id IN ({placeholders})", [uid, *ids])
            conn.commit()
        finally:
            conn.close()
        return ok({"message": f"已删除 {len(ids)} 个节点"})

    @app.delete("/api/kg/nodes/<int:node_id>")
    def kg_delete_node(node_id: int):
        """删除知识点节点（关联边会级联删除）"""
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute("DELETE FROM kg_nodes WHERE user_id = ? AND id = ?", (uid, node_id))
            conn.commit()
        finally:
            conn.close()
        return ok({"message": "已删除"})

    @app.put("/api/kg/nodes/<int:node_id>")
    def kg_update_node(node_id: int):
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        payload = request.get_json(silent=True) or {}
        fields = {k: (payload.get(k) or "").strip() for k in ["name", "chapter", "definition", "examples", "notes"] if k in payload}
        if not fields:
            return ok({"message": "无需更新"})
        if "name" in fields and not fields["name"]:
            return fail("知识点名称不能为空", 400)
        sets = ", ".join(f"{k} = ?" for k in fields)
        params = list(fields.values()) + [uid, node_id]
        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(f"UPDATE kg_nodes SET {sets} WHERE user_id = ? AND id = ?", params)
            conn.commit()
        finally:
            conn.close()
        return ok({"message": "保存成功"})

    @app.post("/api/kg/extract")
    def kg_extract():
        """从 PDF/图片/文本 提取知识点并生成图谱节点与关系"""
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        payload = request.get_json(silent=True) or {}
        text = (payload.get("text") or "").strip()
        upload_id = payload.get("upload_id")  # 若有上传记录，从解析结果提取

        if upload_id:
            conn = db()
            try:
                cur = conn.cursor()
                cur.execute("SELECT parsed_text, file_type FROM kg_uploads WHERE user_id = ? AND id = ?", (uid, int(upload_id)))
                row = cur.fetchone()
            finally:
                conn.close()
            if row:
                text = (row["parsed_text"] or "").strip()

        if not text:
            return fail("请先上传 PDF/图片 或直接输入文本", 400)

        nodes, edges = extract_knowledge_points(text)
        conn = db()
        try:
            cur = conn.cursor()
            id_map = {}  # name -> id
            for n in nodes:
                cur.execute(
                    """
                    INSERT INTO kg_nodes (user_id, name, chapter, definition, examples, notes, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (uid, n["name"], n.get("chapter", ""), n.get("definition", ""), n.get("examples", ""), n.get("notes", ""), datetime.utcnow().isoformat(timespec="seconds") + "Z"),
                )
                id_map[n["name"]] = cur.lastrowid
            for e in edges:
                fid = id_map.get(e["from"])
                tid = id_map.get(e["to"])
                if fid and tid:
                    cur.execute(
                        "INSERT INTO kg_edges (user_id, from_id, to_id, rel_type, created_at) VALUES (?, ?, ?, ?, ?)",
                        (uid, fid, tid, e.get("rel_type", "包含关系"), datetime.utcnow().isoformat(timespec="seconds") + "Z"),
                    )
            conn.commit()
        finally:
            conn.close()
        return ok({"message": f"提取成功，新增 {len(nodes)} 个知识点、{len(edges)} 条关系", "nodes": len(nodes), "edges": len(edges)})

    @app.post("/api/kg/upload")
    def kg_upload():
        """上传 PDF 或图片，解析文本后存入 kg_uploads，供提取接口使用"""
        uid = require_user_id(app)
        if uid is None:
            return fail("未登录或登录已过期", 401)
        if "file" not in request.files:
            return fail("请选择 PDF 或图片文件", 400)
        f = request.files["file"]
        if not f.filename:
            return fail("请选择文件", 400)
        ext = (f.filename or "").rsplit(".", 1)[-1].lower()
        raw = f.read()

        parsed_text = ""
        file_type = "unknown"
        if ext == "pdf":
            file_type = "pdf"
            try:
                from pypdf import PdfReader
                reader = PdfReader(io.BytesIO(raw))
                parsed_text = "\n".join(page.extract_text() or "" for page in reader.pages)
            except Exception as ex:
                return fail(f"PDF 解析失败：{ex}", 400)
        elif ext in ("jpg", "jpeg", "png", "gif", "webp"):
            file_type = "image"
            try:
                import subprocess
                import tempfile
                with tempfile.NamedTemporaryFile(suffix="." + ext, delete=False) as tmp:
                    tmp.write(raw)
                    tmp_path = tmp.name
                try:
                    out = subprocess.run(["tesseract", tmp_path, "stdout", "-l", "chi_sim"], capture_output=True, text=True, timeout=30)
                    parsed_text = out.stdout or ""
                finally:
                    os.unlink(tmp_path)
            except FileNotFoundError:
                parsed_text = "[图片已上传，OCR 需安装 Tesseract。可改为直接粘贴文本到下方输入框。]"
            except Exception as ex:
                parsed_text = f"[OCR 解析异常：{ex}]"

        if not parsed_text.strip():
            parsed_text = "[未能解析出文本内容]"

        conn = db()
        try:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO kg_uploads (user_id, file_type, parsed_text, created_at) VALUES (?, ?, ?, ?)",
                (uid, file_type, parsed_text, datetime.utcnow().isoformat(timespec="seconds") + "Z"),
            )
            conn.commit()
            upload_id = cur.lastrowid
        finally:
            conn.close()
        return ok({"upload_id": upload_id, "parsed_preview": parsed_text[:500] + ("…" if len(parsed_text) > 500 else "")})

    return app


# -----------------------------
# 数据库
# -----------------------------
def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.cursor()
        # schema 版本：v2 清空学生相关数据并重建（班级由老师自定义、学生必属班级）
        cur.execute("CREATE TABLE IF NOT EXISTS _schema_version (k TEXT PRIMARY KEY, v INTEGER)")
        cur.execute("SELECT v FROM _schema_version WHERE k = 'main'")
        row = cur.fetchone()
        version = int(row[0]) if row else 1
        if version < 2:
            cur.executescript(
                """
                PRAGMA foreign_keys = OFF;
                DROP TABLE IF EXISTS scores;
                DROP TABLE IF EXISTS attendance;
                DROP TABLE IF EXISTS exams;
                DROP TABLE IF EXISTS students;
                DROP TABLE IF EXISTS student_groups;
                PRAGMA foreign_keys = ON;
                """
            )
            cur.execute("INSERT OR REPLACE INTO _schema_version (k, v) VALUES ('main', 2)")

        cur.executescript(
            """
            PRAGMA foreign_keys = ON;

            CREATE TABLE IF NOT EXISTS users (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              username TEXT NOT NULL UNIQUE,
              password_hash TEXT NOT NULL,
              email TEXT NOT NULL UNIQUE,
              phone TEXT NOT NULL UNIQUE,
              subject TEXT NOT NULL,
              grade TEXT NOT NULL,
              bio TEXT NOT NULL DEFAULT '',
              avatar_path TEXT NOT NULL DEFAULT '',
              created_at TEXT NOT NULL,
              last_login_at TEXT
            );

            CREATE TABLE IF NOT EXISTS login_records (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              login_at TEXT NOT NULL,
              ip TEXT NOT NULL DEFAULT '',
              user_agent TEXT NOT NULL DEFAULT '',
              FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS reset_codes (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              code TEXT NOT NULL,
              expires_at TEXT NOT NULL,
              used INTEGER NOT NULL DEFAULT 0,
              FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS student_groups (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              name TEXT NOT NULL,
              created_at TEXT NOT NULL,
              UNIQUE(user_id, name),
              FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS students (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              name TEXT NOT NULL,
              student_no TEXT NOT NULL,
              gender TEXT NOT NULL DEFAULT '未知',
              contact TEXT NOT NULL DEFAULT '',
              parent_name TEXT NOT NULL DEFAULT '',
              parent_phone TEXT NOT NULL DEFAULT '',
              group_id INTEGER NOT NULL,
              created_at TEXT NOT NULL,
              UNIQUE(user_id, group_id, student_no),
              FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
              FOREIGN KEY (group_id) REFERENCES student_groups(id) ON DELETE RESTRICT
            );

            CREATE TABLE IF NOT EXISTS attendance (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              day TEXT NOT NULL,
              student_id INTEGER NOT NULL,
              status TEXT NOT NULL,
              created_at TEXT NOT NULL,
              UNIQUE(user_id, day, student_id),
              FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
              FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS exams (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              name TEXT NOT NULL,
              subject TEXT NOT NULL,
              exam_date TEXT NOT NULL,
              created_at TEXT NOT NULL,
              FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS scores (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              exam_id INTEGER NOT NULL,
              student_id INTEGER NOT NULL,
              score REAL NOT NULL,
              created_at TEXT NOT NULL,
              UNIQUE(user_id, exam_id, student_id),
              FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
              FOREIGN KEY (exam_id) REFERENCES exams(id) ON DELETE CASCADE,
              FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS todos (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              title TEXT NOT NULL,
              description TEXT NOT NULL DEFAULT '',
              due_at TEXT NOT NULL,
              remind INTEGER NOT NULL DEFAULT 0,
              completed INTEGER NOT NULL DEFAULT 0,
              created_at TEXT NOT NULL,
              FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS ai_messages (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              tool TEXT NOT NULL,
              prompt TEXT NOT NULL,
              content TEXT NOT NULL,
              created_at TEXT NOT NULL,
              FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS kg_nodes (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              name TEXT NOT NULL,
              chapter TEXT NOT NULL DEFAULT '',
              definition TEXT NOT NULL DEFAULT '',
              examples TEXT NOT NULL DEFAULT '',
              notes TEXT NOT NULL DEFAULT '',
              created_at TEXT NOT NULL,
              FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS kg_edges (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              from_id INTEGER NOT NULL,
              to_id INTEGER NOT NULL,
              rel_type TEXT NOT NULL DEFAULT '包含关系',
              created_at TEXT NOT NULL,
              FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
              FOREIGN KEY (from_id) REFERENCES kg_nodes(id) ON DELETE CASCADE,
              FOREIGN KEY (to_id) REFERENCES kg_nodes(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS kg_uploads (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL,
              file_type TEXT NOT NULL DEFAULT '',
              parsed_text TEXT NOT NULL DEFAULT '',
              created_at TEXT NOT NULL,
              FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


# -----------------------------
# Token（简易实现：签名 + 过期）
# -----------------------------
def _serializer(secret_key: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret_key, salt="teacher-assistant-token-v1")


def sign_token(data: dict[str, Any], secret_key: str, max_age_seconds: int) -> str:
    # max_age_seconds 会在 verify 时使用（token 本身不包含过期信息）
    data2 = dict(data)
    data2["_max_age"] = int(max_age_seconds)
    return _serializer(secret_key).dumps(data2)


def verify_token(token: str, secret_key: str) -> dict[str, Any]:
    # 先不带 max_age 解出来，再用 token 内自带的 _max_age 校验
    data = _serializer(secret_key).loads(token, max_age=TOKEN_REMEMBER_MAX_AGE_SECONDS)
    max_age = int(data.get("_max_age") or TOKEN_MAX_AGE_SECONDS)
    return _serializer(secret_key).loads(token, max_age=max_age)


def get_bearer_token(req) -> Optional[str]:
    auth = req.headers.get("Authorization") or ""
    if not auth.lower().startswith("bearer "):
        return None
    return auth.split(" ", 1)[1].strip() or None


# -----------------------------
# 校验（中文提示）
# -----------------------------
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^1\d{10}$")


def validate_register(
    username: str, password: str, email: str, phone: str, subject: str, grade: str
) -> Optional[str]:
    if not username:
        return "请输入用户名"
    if len(username) < 2:
        return "用户名至少 2 个字符"

    if not password:
        return "请输入密码"
    if len(password) < 6:
        return "密码至少 6 位"

    if not email:
        return "请输入邮箱"
    # 原型中邮箱提示：包含 @，这里给更清晰的中文提示
    if not EMAIL_RE.match(email):
        return "请输入正确的邮箱地址（需包含“@”）"

    if not phone:
        return "请输入手机号"
    if not PHONE_RE.match(phone):
        return "请输入正确的手机号（11 位，以 1 开头）"

    if not subject:
        return "请选择任教科目"
    if subject not in SUBJECT_OPTIONS:
        return "任教科目不合法"

    if not grade:
        return "请选择年级"
    if grade not in GRADE_OPTIONS:
        return "年级不合法"

    return None


def extract_knowledge_points(text: str) -> tuple[list[dict], list[dict]]:
    """从文本中提取知识点（简易规则：分句、取名词短语）及关系（包含/因果）"""
    import re
    nodes = []
    edges = []
    # 按句/段分割
    parts = re.split(r"[。！？\n]+", text)
    seen = set()
    names = []
    for p in parts:
        p = p.strip()
        if len(p) < 2:
            continue
        # 取前 20 字或到标点作为候选名称
        m = re.match(r"^([^，、：:。\s]{2,20})", p)
        if m:
            name = m.group(1).strip()
            if name not in seen and len(name) >= 2:
                seen.add(name)
                names.append(name)
                nodes.append({"name": name, "chapter": "", "definition": p[:200], "examples": "", "notes": ""})

    # 相邻知识点建立“包含关系”，限制边数量
    for i in range(len(names) - 1):
        if len(edges) >= 30:
            break
        edges.append({"from": names[i], "to": names[i + 1], "rel_type": "包含关系"})

    return nodes[:50], edges


def require_user_id(app: Flask) -> Optional[int]:
    token = get_bearer_token(request)
    if not token:
        return None
    try:
        data = verify_token(token, app.config["SECRET_KEY"])
    except Exception:
        return None
    uid = int(data.get("uid") or 0)
    return uid if uid > 0 else None


def generate_ai_content(tool: str, prompt: str, params: dict[str, Any]) -> str:
    # 说明：默认使用“本地模板生成”，保证无需任何第三方 Key 也能正常产出内容。
    # 后续你要接入真实大模型时，可以在这里替换为调用外部 API（并从环境变量读取 Key）。
    tool = tool.strip()
    prompt = prompt.strip()

    if tool == "lesson_plan":
        duration = str(params.get("duration") or "45分钟")
        return (
            f"【教案（自动生成）】\n"
            f"课时：{duration}\n\n"
            f"一、教学目标\n- 知识与技能：围绕“{prompt}”掌握关键概念与基本方法。\n"
            f"- 过程与方法：通过例题讲解 + 分组讨论 + 当堂练习巩固。\n"
            f"- 情感态度与价值观：培养学习兴趣与合作意识。\n\n"
            f"二、重难点\n- 重点：{prompt}的核心概念与典型题型。\n"
            f"- 难点：概念迁移与综合应用。\n\n"
            f"三、教学流程\n1. 导入（5分钟）：情境问题引入。\n"
            f"2. 新授（20分钟）：概念讲解 + 例题示范。\n"
            f"3. 练习（15分钟）：分层练习与讲评。\n"
            f"4. 小结（3分钟）：知识结构梳理。\n"
            f"5. 作业（2分钟）：基础题 + 提升题。\n"
        )
    if tool == "speech":
        level = str(params.get("level") or "详细版")
        return (
            f"【讲稿（{level}）】\n"
            f"同学们好，今天我们学习：{prompt}。\n\n"
            f"（导入）先来看一个问题……\n"
            f"（讲解）我们把关键点分为三步：概念—方法—应用。\n"
            f"（互动）请同学们用自己的话复述要点，并完成随堂练习。\n"
            f"（总结）今天的核心结论是……\n"
        )
    if tool == "ppt_outline":
        return (
            f"【PPT 大纲（自动生成）】\n"
            f"主题：{prompt}\n\n"
            f"1. 封面：主题/授课人/日期\n"
            f"2. 学习目标：本节课要解决什么\n"
            f"3. 核心概念：定义/要点/易错点\n"
            f"4. 例题与方法：典型题型拆解\n"
            f"5. 练习与反馈：当堂训练\n"
            f"6. 小结与作业：知识结构 + 作业布置\n"
        )
    if tool == "class_meeting":
        return (
            f"【班会方案（自动生成）】\n"
            f"主题：{prompt}\n\n"
            f"流程：\n"
            f"1) 开场（5分钟）：主题引入\n"
            f"2) 分享（15分钟）：学生代表发言\n"
            f"3) 互动（15分钟）：情景讨论/小组任务\n"
            f"4) 总结（8分钟）：班主任总结与行动清单\n"
            f"5) 结束（2分钟）：合影/承诺\n"
        )
    if tool == "teaching_plan":
        return (
            f"【阶段教学计划（自动生成）】\n"
            f"依据：{prompt}\n\n"
            f"1. 现状分析：学情与薄弱点\n"
            f"2. 阶段目标：知识点覆盖 + 能力提升\n"
            f"3. 周计划：每周主题/作业/测评\n"
            f"4. 分层策略：基础/提升/拔高\n"
            f"5. 反馈闭环：测-评-补-再测\n"
        )
    return f"【生成结果】\n{prompt}\n\n（提示：未识别的工具类型，已按通用模板输出。）"


# -----------------------------
# 统一返回格式
# -----------------------------
def ok(data: Any = None):
    return jsonify({"ok": True, "data": data}), 200


def fail(message: str, status: int = 400):
    return jsonify({"ok": False, "message": message}), status


app = create_app()

if __name__ == "__main__":
    # Windows 下方便直接运行；生产环境用 gunicorn，例如：gunicorn -w 1 -b 0.0.0.0:$PORT app:app
    app.run(host="127.0.0.1", port=5000, debug=True)

