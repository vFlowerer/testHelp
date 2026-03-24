# 教师助手（原型到代码）

## 技术栈

- **前端**：Vue3 + Element Plus（**CDN 版**，无需打包）
- **后端**：Python Flask
- **数据**：SQLite（本地文件 `data.sqlite3`）

## 功能

- **登录**：用户名 + 密码
- **注册**：用户名、密码、邮箱、手机号、**任教科目（可选项）**、**年级（可选项）**
- **中文提示**：前后端错误信息与校验提示均为中文

## 运行步骤（Windows / PowerShell）

进入项目目录：

```bash
cd E:\testDemo\help\ProtoToCode
```

创建虚拟环境并安装依赖：

```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

启动后端（同时托管前端页面）：

```bash
python app.py
```

打开浏览器访问：

- `http://127.0.0.1:5000/`

## 接口说明（简要）

- `GET /api/meta`：返回科目与年级选项
- `POST /api/auth/register`：注册
- `POST /api/auth/login`：登录（返回 token）
- `GET /api/me`：获取当前登录用户信息（需 `Authorization: Bearer <token>`）

## 可改项

- 科目/年级选项：在 `app.py` 中修改 `SUBJECT_OPTIONS`、`GRADE_OPTIONS`
- Token 有效期：`TOKEN_MAX_AGE_SECONDS`
- Flask 密钥：通过环境变量 `SECRET_KEY` 注入（生产环境务必修改）

