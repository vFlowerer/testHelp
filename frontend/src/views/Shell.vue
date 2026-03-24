<template>
  <div class="app-shell">
    <aside class="side">
      <div class="side-brand">
        <div class="dot"></div>
        <span class="name">教师助手</span>
      </div>
      <div class="side-menu">
        <NMenu
          :value="route.name"
          :options="menuOptions"
          @update:value="(k) => router.push({ name: k })"
        />
      </div>
      <div class="side-footer">
        <NButton type="error" ghost block @click="logout">退出登录</NButton>
      </div>
    </aside>
    <main class="main">
      <div class="topbar">
        <div class="page-title">{{ pageTitle }}</div>
        <NTag type="info">账号：{{ me.username || '—' }}</NTag>
      </div>
      <div class="content">
        <router-view />
      </div>
    </main>
  </div>
</template>

<script setup>
import { reactive, computed, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { NMenu, NButton, NTag, useMessage } from 'naive-ui'
import { axios, clearToken } from '../utils/api'

const router = useRouter()
const route = useRoute()
const message = useMessage()

const me = reactive({ username: '' })
const pageTitle = computed(() => route.meta?.title || '教师助手')

const menuOptions = [
  { label: '仪表盘', key: 'dashboard' },
  { label: '学生管理', key: 'students' },
  { label: '考勤管理', key: 'attendance' },
  { label: '成绩管理', key: 'scores' },
  { label: 'AI 教学助手', key: 'ai' },
  { label: '知识图谱', key: 'knowledge' },
  { label: '日历代办', key: 'todos' },
  { label: '个人设置', key: 'settings' },
]

async function loadMe() {
  const r = await axios.get('/api/me')
  me.username = r.data.data.username
}

function logout() {
  clearToken()
  message.success('已退出登录')
  router.replace({ name: 'auth' })
}

onMounted(loadMe)
</script>

<style scoped>
.app-shell {
  height: 100vh;
  display: grid;
  grid-template-columns: 220px 1fr;
  background: var(--background);
}
.side {
  background: var(--sidebar);
  border-right: 1px solid var(--sidebar-border);
  display: flex;
  flex-direction: column;
}
.side-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 20px 16px;
  font-weight: 600;
  color: var(--sidebar-foreground);
}
.dot {
  width: 32px;
  height: 32px;
  border-radius: var(--radius);
  background: var(--sidebar-primary);
}
.side-menu {
  flex: 1;
  overflow: auto;
  padding: 8px;
}
.side-footer {
  padding: 12px 12px 16px;
  border-top: 1px solid var(--sidebar-border);
}
.main {
  display: grid;
  grid-template-rows: 52px 1fr;
  min-width: 0;
}
.topbar {
  background: var(--card);
  border-bottom: 1px solid var(--border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 20px;
}
.page-title {
  font-weight: 600;
  font-size: 16px;
  color: var(--foreground);
}
.content {
  padding: 20px;
  overflow: auto;
}
</style>
