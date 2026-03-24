# 用 Netlify（免费）部署本项目的说明

## 重要概念（请先读）

| 部分 | 能否放在 Netlify？ | 原因 |
|------|-------------------|------|
| **Vue 打包后的网页**（`static/spa` 里的文件） | ✅ 可以 | Netlify 就是托管静态文件的 |
| **Flask 后端 + SQLite 数据库** | ❌ 不能直接放 | Netlify **不能**像你家电脑一样长期运行 Python 程序 |

所以：**Netlify 放网站界面，后端要放在另一台能跑 Python 的服务上**（下面有免费选项）。

---

## 整体架构（你需要两个「免费」服务）

```
用户浏览器
    ↓ 打开网站
Netlify（免费）→ 只提供 HTML/JS/CSS（你的前端）
    ↓ 登录、保存数据等请求发到
Render / Railway / Fly.io 等（免费额度）→ 运行 Flask + 数据库
```

---

## 第一步：准备 GitHub 仓库

1. 注册 [GitHub](https://github.com) 账号。
2. 把 `ProtoToCode` 整个文件夹上传到 GitHub 成一个仓库（可用 GitHub Desktop，图形界面，不用命令行也可以）。

---

## 第二步：在 Netlify 部署前端

1. 打开 [https://www.netlify.com](https://www.netlify.com) ，用 GitHub 登录。
2. **Add new site** → **Import an existing project** → 选你的仓库。
3. 构建设置（一般会自动读 `netlify.toml`）：
   - **Build command**：`cd frontend && npm ci && npm run build`
   - **Publish directory**：`static/spa`
4. **必须先部署后端**，拿到后端网址（下一步），再回到 Netlify：
   - 进入 **Site configuration → Environment variables**
   - 新增变量：**Key** = `VITE_API_BASE_URL`，**Value** = 你的后端根地址，例如 `https://xxx.onrender.com`（**不要**末尾 `/`）
5. 保存后，在 Netlify 里 **Trigger deploy** 重新构建一次（因为 `VITE_API_BASE_URL` 要在构建时写进前端）。

部署成功后，你会得到一个地址，例如：`https://你的项目名.netlify.app`

---

## 第三步：部署 Flask 后端（免费示例：Render）

> 以下仅为一种常见免费方案，也可用 Railway、Fly.io 等，思路类似。

1. 注册 [https://render.com](https://render.com) ，用 GitHub 登录。
2. **New** → **Web Service**，选同一仓库。
3. 设置示例：
   - **Root Directory**：留空或填仓库根目录（含 `app.py` 的那一层）
   - **Runtime**：Python 3
   - **Build Command**：`pip install -r requirements.txt`
   - **Start Command**：`gunicorn -w 1 -b 0.0.0.0:$PORT app:app`
   - 说明：`app.py` 末尾已暴露全局 `app` 实例，供 gunicorn 加载
4. **Environment** 里添加：
   - `ALLOWED_ORIGINS` = `https://你的项目名.netlify.app`（多个用英文逗号分隔）
   - `SECRET_KEY` = 一串随机长字符串（不要用默认值）
5. 部署完成后，复制 Render 给你的 **HTTPS 地址**，填到 Netlify 的 `VITE_API_BASE_URL`，再重新构建前端。

**注意（免费后端常见问题）：**

- 免费实例**一段时间没人访问会休眠**，第一次打开可能较慢。
- Render 免费盘的 **SQLite 文件在重启后可能丢失**（或需挂载磁盘，视平台而定）。正式长期使用建议换付费数据库或固定服务器。

---

## 第四步：本地开发不变

本地仍可用：

- `python app.py` 跑后端
- `cd frontend && npm run dev` 跑前端（不写 `VITE_API_BASE_URL` 时，API 仍走相对路径，和原来一样）

---

## 常见问题

**Q：为什么不能整个项目只放 Netlify？**  
A：Netlify 不提供「一直运行的 Python 进程 + 你的 SQLite 文件」这种模式；它擅长静态网页和少量无服务器函数，不适合直接替代 Flask 整套后端。

**Q：我只想免费，最省事组合？**  
A：**Netlify（前端）+ Render（后端）** 是常见组合；都要分别注册、分别设环境变量。

**Q：域名能用我自己的吗？**  
A：可以。Netlify 和 Render 各自支持绑定自定义域名，在对应后台按说明添加 DNS 记录即可。

---

## 技术说明（给帮忙部署的人）

- 前端通过 `VITE_API_BASE_URL` 指向后端；`flask-cors` + `ALLOWED_ORIGINS` 放行 Netlify 域名。
- 路由为 **Hash 模式**（`#/dashboard`），Netlify 无需额外 SPA 重定向规则。
