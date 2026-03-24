import { createRouter, createWebHashHistory } from 'vue-router'
import { getToken, clearToken } from '../utils/api'
import { axios } from '../utils/api'

const routes = [
  { path: '/auth', name: 'auth', component: () => import('../views/AuthView.vue'), meta: { title: '登录/注册' } },
  {
    path: '/',
    component: () => import('../views/Shell.vue'),
    children: [
      { path: '', redirect: { name: 'dashboard' } },
      { path: 'dashboard', name: 'dashboard', component: () => import('../views/DashboardView.vue'), meta: { title: '仪表盘' } },
      { path: 'students', name: 'students', component: () => import('../views/StudentsView.vue'), meta: { title: '学生管理' } },
      { path: 'attendance', name: 'attendance', component: () => import('../views/AttendanceView.vue'), meta: { title: '考勤管理' } },
      { path: 'scores', name: 'scores', component: () => import('../views/ScoresView.vue'), meta: { title: '成绩管理' } },
      { path: 'ai', name: 'ai', component: () => import('../views/AiView.vue'), meta: { title: 'AI 教学助手' } },
      { path: 'knowledge', name: 'knowledge', component: () => import('../views/KnowledgeView.vue'), meta: { title: '知识图谱' } },
      { path: 'todos', name: 'todos', component: () => import('../views/TodosView.vue'), meta: { title: '日历代办' } },
      { path: 'settings', name: 'settings', component: () => import('../views/SettingsView.vue'), meta: { title: '个人设置' } },
    ],
  },
  { path: '/:pathMatch(.*)*', redirect: { name: 'dashboard' } },
]

const router = createRouter({ history: createWebHashHistory(), routes })

router.beforeEach(async (to) => {
  if (to.name === 'auth') return true
  const token = getToken()
  if (!token) return { name: 'auth' }
  try {
    await axios.get('/api/me')
    return true
  } catch (_) {
    clearToken()
    return { name: 'auth' }
  }
})

export default router
