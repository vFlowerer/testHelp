<template>
  <div class="todos-layout">
    <aside class="todos-sidebar" :class="{ collapsed: sidebarCollapsed }">
      <div class="sidebar-toggle" @click="sidebarCollapsed = !sidebarCollapsed" :title="sidebarCollapsed ? '展开侧栏' : '收起侧栏'">
        <span>{{ sidebarCollapsed ? '›' : '‹' }}</span>
      </div>
      <template v-if="!sidebarCollapsed">
        <NCard class="sidebar-calendar-card" size="small" :bordered="false" embedded>
          <NCalendar
            v-model:value="calendarValue"
            @update:value="onCalendarSelect"
            :default-value="today"
            class="mini-calendar antd-style"
          >
            <template #header="{ year, month }">
              <span>{{ year }}年 {{ month }}月</span>
            </template>
            <template #default="{ year, month, date }">
              <span
                v-if="hasTodoOnDate(year, month, date)"
                class="calendar-todo-dot"
              ></span>
            </template>
          </NCalendar>
          <NButton size="tiny" quaternary block class="calendar-now-btn" @click="goToday">此刻</NButton>
        </NCard>
        <div class="sidebar-actions">
          <NCheckbox v-model:checked="showCompleted" size="small">已完成</NCheckbox>
          <NButton quaternary size="small" block @click="exportExcel">导出</NButton>
        </div>
      </template>
    </aside>

    <main class="todos-main">
      <div class="todos-header">
        <div class="header-left">
          <NButton quaternary size="small" @click="goToday">今天</NButton>
          <div class="nav-arrows">
            <NButton quaternary circle size="small" @click="prevPeriod">‹</NButton>
            <NButton quaternary circle size="small" @click="nextPeriod">›</NButton>
          </div>
          <span class="date-range">{{ dateRangeText }}</span>
        </div>
        <div class="header-right">
          <NButtonGroup>
            <NButton :type="viewMode === 'day' ? 'primary' : 'default'" size="small" @click="viewMode = 'day'">日</NButton>
            <NButton :type="viewMode === 'week' ? 'primary' : 'default'" size="small" @click="viewMode = 'week'">周</NButton>
            <NButton :type="viewMode === 'month' ? 'primary' : 'default'" size="small" @click="viewMode = 'month'">月</NButton>
          </NButtonGroup>
          <NButton type="primary" size="small" @click="openCreate(null)">创建日程</NButton>
        </div>
      </div>

      <div class="schedule-content">
        <!-- 日 view / 周 view: 时间网格 -->
        <template v-if="viewMode === 'day' || viewMode === 'week'">
          <div class="schedule-grid" :class="viewMode">
            <div class="grid-header">
              <div class="time-col"></div>
              <div
                v-for="d in displayedDays"
                :key="d.key"
                class="day-col"
                :class="{ today: d.isToday }"
              >
                <div class="day-name">{{ d.weekday }}</div>
                <div class="day-date">{{ d.dateDisplay }}</div>
              </div>
            </div>
            <div class="grid-body">
              <div class="time-col">
                <div v-for="h in hours" :key="h" class="time-cell">{{ h }}:00</div>
              </div>
              <div
                v-for="d in displayedDays"
                :key="d.key"
                class="day-col slots-col"
                :class="{ today: d.isToday }"
              >
                <div class="slots">
                  <div
                    v-for="h in hours"
                    :key="h"
                    class="slot"
                    @click="openCreate({ date: d.dateStr, hour: h })"
                  ></div>
                </div>
                <div class="events-layer">
                  <div
                    v-for="ev in eventsForDay(d)"
                    :key="ev.id"
                    class="event-block"
                    :class="{ completed: ev.completed }"
                    :style="eventStyle(ev, d)"
                    @click.stop="openEdit(ev)"
                  >
                    <span class="event-time">{{ ev.timeLabel }}</span>
                    <span class="event-title">{{ ev.title }}</span>
                  </div>
                  <div v-if="isCurrentDay(d)" class="now-line" :style="nowLineStyle"></div>
                </div>
              </div>
            </div>
          </div>
        </template>

        <!-- 月 view: 大月历网格 + 本月待办 -->
        <template v-else>
          <div class="month-view">
            <div class="month-calendar-wrap">
              <NCalendar
                v-model:value="calendarValue"
                @update:value="onCalendarSelect"
                class="month-grid-calendar"
              />
            </div>
            <div class="month-events">
              <div class="section-title">本月待办</div>
              <div v-for="ev in monthViewEvents" :key="ev.id" class="month-event-item" :class="{ completed: ev.completed }">
                <div class="event-dot"></div>
                <div class="event-info">
                  <span class="event-time-sm">{{ ev.due_at }}</span>
                  <span class="event-title">{{ ev.title }}</span>
                </div>
                <div class="event-actions">
                  <NButton text size="tiny" @click="toggle(ev)">{{ ev.completed ? '未完成' : '完成' }}</NButton>
                  <NButton text type="error" size="tiny" @click="remove(ev)">删除</NButton>
                </div>
              </div>
              <div v-if="!monthViewEvents.length" class="muted">暂无待办</div>
            </div>
          </div>
        </template>
      </div>
    </main>
  </div>

  <NModal
    v-model:show="dialogVisible"
    :title="editId ? '编辑待办' : '新建待办'"
    preset="card"
    style="width: 480px"
    :bordered="false"
  >
    <NForm ref="formRef" :model="form" :rules="rules" label-placement="top">
      <NFormItem path="title" label="添加主题">
        <NInput v-model:value="form.title" placeholder="请输入待办标题" />
      </NFormItem>
      <NFormItem path="due_at" label="时间">
        <NDatePicker
            v-model:formatted-value="form.due_at"
            type="datetime"
            format="yyyy-MM-dd HH:mm"
            value-format="yyyy-MM-dd HH:mm"
            placeholder="选择日期时间"
            style="width: 100%"
          />
      </NFormItem>
      <NFormItem label="描述">
        <NInput v-model:value="form.description" type="textarea" :rows="3" placeholder="添加描述（可选）" />
      </NFormItem>
      <NFormItem>
        <NSwitch v-model:value="form.remind">
          <template #checked>开启提醒</template>
          <template #unchecked>不提醒</template>
        </NSwitch>
      </NFormItem>
    </NForm>
    <template #footer>
      <div class="dialog-footer">
        <NButton @click="dialogVisible = false">取消</NButton>
        <NButton type="primary" :loading="loading" @click="submit">保存</NButton>
      </div>
    </template>
  </NModal>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import {
  NCalendar,
  NCard,
  NDatePicker,
  NButton,
  NButtonGroup,
  NInput,
  NForm,
  NFormItem,
  NSwitch,
  NModal,
  NCheckbox,
} from 'naive-ui'
import { axios, downloadByUrl, apiErrorMessage } from '../utils/api'
import { useMessage, useDialog, useNotification } from 'naive-ui'

const message = useMessage()
const dialog = useDialog()
const notification = useNotification()

const loading = ref(false)
const viewMode = ref('week')
const showCompleted = ref(true)
const sidebarCollapsed = ref(false)
const calendarValue = ref(Date.now())

const cursorDate = ref(new Date())
const dialogVisible = ref(false)
const editId = ref(null)
const formRef = ref()
const form = reactive({ title: '', description: '', due_at: '', remind: true })

const rules = {
  title: [{ required: true, message: '请输入待办标题', trigger: 'blur' }],
  due_at: [{ required: true, message: '请选择时间', trigger: 'blur', type: 'string' }],
}

const today = new Date()
const hours = [8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22]
const items = ref([])
const calendarMonthTodos = ref([])

function fmt(d) {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

const displayedDays = computed(() => {
  const start = new Date(cursorDate.value)
  const days = []
  const n = viewMode.value === 'day' ? 1 : 7
  const d0 = viewMode.value === 'week' ? start.getDay() : 0
  start.setDate(start.getDate() - d0)
  for (let i = 0; i < n; i++) {
    const d = new Date(start)
    d.setDate(start.getDate() + i)
    days.push({
      key: fmt(d),
      dateStr: fmt(d),
      date: d,
      weekday: '日一二三四五六'[d.getDay()],
      dateDisplay: `${d.getMonth() + 1}/${d.getDate()}`,
      isToday: fmt(d) === fmt(today),
    })
  }
  return days
})

const dateRangeText = computed(() => {
  if (viewMode.value === 'day') {
    const d = displayedDays.value[0]
    return d ? `${d.date.getFullYear()}年${d.date.getMonth() + 1}月${d.date.getDate()}日` : ''
  }
  if (viewMode.value === 'month') {
    const d = new Date(calendarValue.value)
    return `${d.getFullYear()}年${d.getMonth() + 1}月`
  }
  const first = displayedDays.value[0]
  const last = displayedDays.value[displayedDays.value.length - 1]
  if (!first || !last) return ''
  return `${first.date.getFullYear()}年${first.date.getMonth() + 1}月${first.date.getDate()}日 - ${last.date.getMonth() + 1}月${last.date.getDate()}日`
})

const monthViewEvents = computed(() => {
  if (viewMode.value !== 'month') return []
  const d = new Date(calendarValue.value)
  const y = d.getFullYear()
  const m = d.getMonth()
  return items.value.filter((t) => {
    const p = (t.due_at || '').match(/^(\d{4})-(\d{2})-(\d{2})/)
    if (!p) return false
    return parseInt(p[1]) === y && parseInt(p[2]) === m + 1
  })
})

function goToday() {
  cursorDate.value = new Date()
  calendarValue.value = Date.now()
}

function prevPeriod() {
  const d = new Date(cursorDate.value)
  if (viewMode.value === 'day') d.setDate(d.getDate() - 1)
  else if (viewMode.value === 'week') d.setDate(d.getDate() - 7)
  else if (viewMode.value === 'month') d.setMonth(d.getMonth() - 1)
  cursorDate.value = d
  calendarValue.value = d.getTime()
}

function nextPeriod() {
  const d = new Date(cursorDate.value)
  if (viewMode.value === 'day') d.setDate(d.getDate() + 1)
  else if (viewMode.value === 'week') d.setDate(d.getDate() + 7)
  else if (viewMode.value === 'month') d.setMonth(d.getMonth() + 1)
  cursorDate.value = d
  calendarValue.value = d.getTime()
}

function onCalendarSelect(ts) {
  cursorDate.value = new Date(ts)
}

function hasTodoOnDate(year, month, date) {
  const key = `${year}-${String(month).padStart(2, '0')}-${String(date).padStart(2, '0')}`
  return calendarMonthTodos.value.some((t) => {
    const m = (t.due_at || '').match(/^(\d{4}-\d{2}-\d{2})/)
    return m && m[1] === key && !t.completed
  })
}


async function load() {
  loading.value = true
  try {
    let start = cursorDate.value
    let end = cursorDate.value
    if (viewMode.value === 'day') {
      start = end = displayedDays.value[0]?.dateStr || fmt(cursorDate.value)
    } else if (viewMode.value === 'week') {
      start = displayedDays.value[0]?.dateStr || ''
      end = displayedDays.value[displayedDays.value.length - 1]?.dateStr || ''
    } else {
      const d = new Date(calendarValue.value)
      start = fmt(new Date(d.getFullYear(), d.getMonth(), 1))
      end = fmt(new Date(d.getFullYear(), d.getMonth() + 1, 0))
    }
    const params = {}
    if (start && end && viewMode.value !== 'month') {
      params.start_date = start
      params.end_date = end
    } else if (viewMode.value === 'month') {
      params.start_date = start
      params.end_date = end
    }
    if (!showCompleted.value) params.completed = '0'
    const r = await axios.get('/api/todos', { params })
    items.value = r.data.data.items || []

    const cal = new Date(calendarValue.value)
    const calStart = fmt(new Date(cal.getFullYear(), cal.getMonth(), 1))
    const calEnd = fmt(new Date(cal.getFullYear(), cal.getMonth() + 1, 0))
    const calRes = await axios.get('/api/todos', {
      params: { start_date: calStart, end_date: calEnd, completed: '0' },
    })
    calendarMonthTodos.value = calRes.data.data.items || []
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

function eventsForDay(dayInfo) {
  const dayStr = dayInfo.dateStr
  return items.value.filter((t) => {
    const m = (t.due_at || '').match(/^(\d{4}-\d{2}-\d{2})\s+(\d{1,2}):(\d{2})/)
    if (!m) return false
    return m[1] === dayStr && hours.includes(parseInt(m[2]))
  }).map((t) => {
    const m = (t.due_at || '').match(/(\d{1,2}):(\d{2})/)
    return {
      ...t,
      timeLabel: m ? `${m[1]}:${m[2]}` : '',
    }
  })
}

function eventStyle(ev, dayInfo) {
  const m = (ev.due_at || '').match(/(\d{1,2}):(\d{2})/)
  if (!m) return {}
  const hourIdx = hours.indexOf(parseInt(m[1]))
  if (hourIdx < 0) return {}
  const top = (hourIdx / hours.length) * 100 + (parseInt(m[2]) / 60) * (100 / hours.length)
  return {
    top: `${top}%`,
    height: 'calc(100% / ' + hours.length + ' * 0.8)',
  }
}

function isCurrentDay(d) {
  return d.dateStr === fmt(today)
}

const nowLineStyle = computed(() => {
  const now = new Date()
  const h = now.getHours()
  const m = now.getMinutes()
  const firstHour = hours[0]
  const lastHour = hours[hours.length - 1]
  if (h < firstHour || h > lastHour) return { display: 'none' }
  const hourIdx = hours.indexOf(h)
  const top = (hourIdx / hours.length) * 100 + (m / 60) * (100 / hours.length)
  return { top: `${top}%` }
})

function openCreate(slot) {
  editId.value = null
  form.title = ''
  form.description = ''
  form.remind = true
  if (slot?.date && slot?.hour !== undefined) {
    form.due_at = `${slot.date} ${String(slot.hour).padStart(2, '0')}:00`
  } else {
    const d = displayedDays.value[0] || { dateStr: fmt(cursorDate.value) }
    form.due_at = `${d.dateStr} 09:00`
  }
  dialogVisible.value = true
}

function openEdit(row) {
  editId.value = row.id
  form.title = row.title
  form.description = row.description || ''
  form.due_at = row.due_at || ''
  form.remind = !!row.remind
  dialogVisible.value = true
}

async function submit() {
  try {
    await formRef.value?.validate()
  } catch (_) {
    return
  }
  loading.value = true
  try {
    if (editId.value) {
      await axios.put('/api/todos/' + editId.value, { ...form })
      message.success('保存成功')
    } else {
      await axios.post('/api/todos', { ...form })
      message.success('创建成功')
    }
    dialogVisible.value = false
    await load()
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

async function toggle(row) {
  await axios.put('/api/todos/' + row.id, { completed: !row.completed })
  await load()
}

async function remove(row) {
  dialog.warning({
    title: '确认删除',
    content: '确定要删除该待办吗？',
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      await axios.delete('/api/todos/' + row.id)
      message.success('已删除')
      await load()
    },
  })
}

async function exportExcel() {
  await downloadByUrl('/api/todos/export', '待办导出.xlsx', (m) => message.error(m))
}

let timer = null
async function poll() {
  try {
    const r = await axios.get('/api/todos/due-soon', { params: { minutes: 3 } })
    const due = r.data.data.items || []
    due.forEach((x) => {
      notification.warning({
        title: '待办提醒',
        content: `"${x.title}" 即将到期（${x.due_at}）`,
        duration: 6000,
      })
    })
  } catch (_) {}
}

onMounted(() => {
  load()
  timer = setInterval(poll, 30 * 1000)
})
onBeforeUnmount(() => timer && clearInterval(timer))

watch([viewMode, cursorDate, calendarValue, showCompleted], load)
watch(calendarValue, () => {
  cursorDate.value = new Date(calendarValue.value)
})
</script>

<style scoped>
.todos-layout {
  display: grid;
  grid-template-columns: auto 1fr;
  min-height: 560px;
  background: var(--card);
  border-radius: 10px;
  border: 1px solid var(--border);
  overflow: hidden;
}
.todos-sidebar {
  width: 220px;
  border-right: 1px solid var(--border);
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  transition: width 0.2s ease, padding 0.2s ease;
}
.todos-sidebar.collapsed {
  width: 48px;
  padding: 12px 8px;
}
.todos-sidebar.collapsed .sidebar-toggle span {
  transform: none;
}
.sidebar-toggle {
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 6px;
  cursor: pointer;
  color: var(--muted-foreground);
  flex-shrink: 0;
}
.sidebar-toggle:hover {
  background: var(--muted);
  color: var(--foreground);
}
.sidebar-toggle span {
  font-size: 18px;
  font-weight: 300;
}
.sidebar-calendar-card {
  flex-shrink: 0;
  max-height: 50vh;
  overflow: hidden;
  padding: 12px !important;
  border-radius: 8px;
  background: linear-gradient(180deg, var(--muted) 0%, var(--card) 100%);
  box-shadow: 0 1px 3px rgba(0,0,0,0.06);
}
.sidebar-calendar-card :deep(.n-calendar) {
  --n-calendar-title-font-size: 14px;
  --n-calendar-title-font-weight: 600;
  --n-calendar-title-text-color: var(--foreground);
  --n-calendar-days-font-size: 13px;
  --n-calendar-days-text-color: #475569;
  --n-calendar-days-height: 32px;
}
.sidebar-calendar-card :deep(.n-calendar .n-calendar-header),
.sidebar-calendar-card :deep(.n-calendar .n-calendar-body) {
  padding: 0;
}
.sidebar-calendar-card :deep(.n-calendar-dates) {
  margin-top: 8px;
}
.sidebar-calendar-card :deep(.n-calendar-cell) {
  border-radius: 4px;
  transition: all 0.15s ease;
  position: relative;
}
.sidebar-calendar-card :deep(.n-calendar-cell:hover) {
  background: rgba(0, 0, 0, 0.06) !important;
}
.sidebar-calendar-card :deep(.n-calendar-cell--current),
.sidebar-calendar-card :deep(.n-calendar-cell--selected) {
  background: var(--primary) !important;
  color: var(--primary-foreground) !important;
  font-weight: 600;
  border-radius: 4px;
}
.sidebar-calendar-card :deep(.n-calendar-cell--other-month) {
  color: #bfbfbf !important;
}
.calendar-todo-dot {
  position: absolute;
  top: 4px;
  right: 4px;
  width: 4px;
  height: 4px;
  border-radius: 50%;
  background: currentColor;
  opacity: 0.9;
}
.sidebar-calendar-card :deep(.n-calendar-cell--selected) .calendar-todo-dot,
.sidebar-calendar-card :deep(.n-calendar-cell--current) .calendar-todo-dot {
  background: var(--card);
}
.calendar-now-btn {
  margin-top: 8px;
}
.sidebar-actions {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-top: auto;
}
.todos-main {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.todos-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border);
}
.header-left {
  display: flex;
  align-items: center;
  gap: 12px;
}
.nav-arrows {
  display: flex;
  gap: 4px;
}
.date-range {
  font-size: 14px;
  font-weight: 500;
  color: var(--foreground);
}
.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
}
.schedule-content {
  flex: 1;
  overflow: auto;
  padding: 16px;
}
.schedule-grid {
  display: flex;
  flex-direction: column;
  min-height: 400px;
}
.schedule-grid.week .day-col {
  flex: 1;
  min-width: 0;
}
.schedule-grid.day .day-col {
  flex: 3;
}
.grid-header {
  display: flex;
  border-bottom: 1px solid var(--border);
}
.grid-header .time-col {
  width: 48px;
  flex-shrink: 0;
}
.grid-header .day-col {
  flex: 1;
  padding: 8px;
  text-align: center;
}
.grid-header .day-col.today {
  background: rgba(166, 124, 82, 0.08);
}
.day-name {
  font-size: 12px;
  color: var(--muted-foreground);
}
.day-date {
  font-size: 14px;
  font-weight: 600;
  color: var(--foreground);
}
.grid-body {
  display: flex;
  flex: 1;
  position: relative;
}
.grid-body .time-col {
  width: 48px;
  flex-shrink: 0;
  padding-top: 4px;
}
.time-cell {
  height: 48px;
  font-size: 12px;
  color: var(--muted-foreground);
  line-height: 48px;
}
.slots-col {
  position: relative;
  border-left: 1px solid var(--border);
}
.slots-col.today {
  background: rgba(166, 124, 82, 0.04);
}
.slots {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
}
.slot {
  flex: 1;
  min-height: 48px;
  cursor: pointer;
}
.slot:hover {
  background: rgba(166, 124, 82, 0.06);
}
.events-layer {
  position: absolute;
  inset: 0;
  pointer-events: none;
}
.events-layer > * {
  pointer-events: auto;
}
.event-block {
  position: absolute;
  left: 4px;
  right: 4px;
  padding: 4px 8px;
  background: var(--primary);
  color: var(--primary-foreground);
  border-radius: 6px;
  cursor: pointer;
  overflow: hidden;
  font-size: 12px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.event-block:hover {
  background: #8d6e4c;
}
.event-block.completed {
  background: #9a8b78;
  text-decoration: line-through;
}
.now-line {
  position: absolute;
  left: 0;
  right: 0;
  height: 2px;
  background: #ef4444;
  pointer-events: none;
  z-index: 10;
}
.now-line::before {
  content: '';
  position: absolute;
  left: 0;
  top: 50%;
  transform: translateY(-50%);
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #ef4444;
}
.event-time {
  font-size: 11px;
  opacity: 0.9;
}
.event-title {
  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.month-view {
  display: flex;
  flex-direction: column;
  gap: 24px;
}
.month-calendar-wrap {
  flex-shrink: 0;
  max-height: 50vh;
  border: 1px solid var(--border);
  border-radius: 8px;
  overflow: hidden;
  background: var(--card);
}
.month-calendar-wrap :deep(.n-calendar) {
  height: 100%;
}
.month-calendar-wrap :deep([class*="calendar"]) {
  padding: 16px;
}
.month-calendar-wrap :deep([class*="date"]) {
  border-radius: 50%;
}
.month-calendar-wrap :deep([class*="selected"]) {
  background: var(--primary) !important;
  color: var(--primary-foreground) !important;
}
.month-calendar-wrap :deep([class*="current"]) {
  background: rgba(166, 124, 82, 0.12) !important;
  color: var(--primary) !important;
  font-weight: 600;
}
.month-events {
  flex: 1;
  min-height: 0;
  padding: 0;
}
.month-event-item {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  border-radius: 8px;
  margin-bottom: 8px;
  background: var(--muted);
}
.month-event-item.completed {
  opacity: 0.7;
}
.month-event-item .event-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--primary);
  flex-shrink: 0;
}
.month-event-item.completed .event-dot {
  background: #9a8b78;
}
.month-event-item .event-info {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.event-time-sm {
  font-size: 12px;
  color: var(--muted-foreground);
}
.event-info .event-title {
  font-weight: 500;
  color: var(--foreground);
}
.event-actions {
  display: flex;
  gap: 4px;
}
.dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
.muted {
  color: var(--muted-foreground);
  font-size: 14px;
}
@media (max-width: 900px) {
  .todos-layout {
    grid-template-columns: 1fr;
  }
  .month-view {
    grid-template-columns: 1fr;
  }
}
</style>
