import axios from 'axios'

export function apiErrorMessage(err) {
  const backendMsg = err?.response?.data?.message
  if (backendMsg) return String(backendMsg)
  const raw = String(err?.message || '')
  const status = err?.response?.status
  const map = {
    'Network Error': '网络连接失败，请检查网络后重试',
    'timeout': '请求超时，请稍后重试',
    'timeout of': '请求超时，请稍后重试',
  }
  for (const [k, v] of Object.entries(map)) {
    if (raw.includes(k)) return v
  }
  if (status === 401) return '未登录或登录已过期，请重新登录'
  if (status === 403) return '没有操作权限'
  if (status === 404) return '请求的资源不存在'
  if (status >= 500) return '服务器繁忙，请稍后重试'
  return raw || '请求失败，请稍后重试'
}

export const TOKEN_KEY = 'teacher_assistant_token'
export const REMEMBER_KEY = 'teacher_assistant_remember'

export function setToken(token) {
  localStorage.setItem(TOKEN_KEY, token)
}
export function getToken() {
  return localStorage.getItem(TOKEN_KEY) || ''
}
export function clearToken() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(REMEMBER_KEY)
}

/** Netlify 等静态托管时，在构建环境变量中设置 VITE_API_BASE_URL 为后端完整地址（含 https://，无末尾斜杠） */
axios.defaults.baseURL = import.meta.env.VITE_API_BASE_URL || ''
axios.interceptors.request.use((config) => {
  const token = getToken()
  if (token) {
    config.headers = config.headers || {}
    config.headers['Authorization'] = 'Bearer ' + token
  }
  return config
})

/**
 * @param {string} url
 * @param {string} [defaultFilename]
 * @param {(msg: string) => void} [onError] - callback for error messages (e.g. message.error)
 */
export async function downloadByUrl(url, defaultFilename, onError) {
  try {
    const res = await axios.get(url, { responseType: 'blob' })
    if (res.status < 200 || res.status >= 300) {
      const text = await res.data.text()
      let msg = '下载失败'
      try {
        const j = JSON.parse(text)
        msg = j.message || msg
      } catch (_) {}
      onError?.(msg)
      return
    }
    const blob = res.data
    let filename = defaultFilename || 'download'
    if (!defaultFilename) {
      const cd = res.headers['content-disposition'] || ''
      const m = cd.match(/filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/)
      if (m && m[1]) filename = decodeURIComponent(m[1].replace(/['"]/g, '').trim())
    }
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = filename
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(a.href), 200)
  } catch (err) {
    onError?.(apiErrorMessage(err))
  }
}

export { axios }
