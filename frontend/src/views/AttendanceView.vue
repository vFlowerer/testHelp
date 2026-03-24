<template>
  <div class="card card-pad">
    <div class="table-actions">
      <div class="seg">
        <NDatePicker v-model:formatted-value="day" type="date" value-format="yyyy-MM-dd" />
        <NSelect
          v-model:value="groupId"
          placeholder="按班级筛选"
          clearable
          :options="groupOptions"
          style="width: 140px"
        />
        <NSelect
          v-model:value="filterStatus"
          placeholder="按状态筛选"
          clearable
          :options="statusOptions"
          style="width: 140px"
        />
        <span class="muted">默认出勤：未标记视为"出勤"</span>
      </div>
      <div class="tool-row">
        <NButton @click="exportExcel">导出报表</NButton>
        <NButton type="primary" :loading="loading" @click="save">保存</NButton>
      </div>
    </div>
    <div class="spacer"></div>
    <NDataTable :columns="columns" :data="filtered" :loading="loading" />
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import { NDatePicker, NSelect, NButton, NDataTable, NRadioGroup, NRadioButton } from 'naive-ui'
import { axios, downloadByUrl, apiErrorMessage } from '../utils/api'
import { useMessage } from 'naive-ui'

const message = useMessage()

const loading = ref(false)
const day = ref(new Date().toISOString().slice(0, 10))
const groupId = ref('')
const groups = ref([])
const items = ref([])
const statusOptionsList = ['出勤', '迟到', '早退', '请假', '旷课']
const filterStatus = ref('')

const statusOptions = statusOptionsList.map((s) => ({ label: s, value: s }))
const groupOptions = computed(() =>
  groups.value.map((g) => ({ label: g.name, value: String(g.id) }))
)

const filtered = computed(() => {
  if (!filterStatus.value) return items.value
  return items.value.filter((x) => x.status === filterStatus.value)
})

const columns = [
  { title: '班级', key: 'group_name', width: 100 },
  { title: '姓名', key: 'name', minWidth: 100 },
  { title: '学号', key: 'student_no', minWidth: 100 },
  {
    title: '状态',
    key: 'status',
    minWidth: 220,
    render: (row) => {
      return h(
        NRadioGroup,
        {
          value: row.status,
          'onUpdate:value': (v) => (row.status = v),
          size: 'small',
        },
        () =>
          statusOptionsList.map((s) =>
            h(NRadioButton, { key: s, value: s }, () => s)
          )
      )
    },
  },
]

import { h } from 'vue'

async function loadGroups() {
  const r = await axios.get('/api/student-groups')
  groups.value = r.data.data.items || []
}

async function load() {
  loading.value = true
  try {
    await loadGroups()
    const r = await axios.get('/api/attendance', {
      params: { day: day.value, group_id: groupId.value || undefined },
    })
    items.value = r.data.data.items || []
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

async function save() {
  loading.value = true
  try {
    await axios.post('/api/attendance/mark', {
      day: day.value,
      items: items.value.map((x) => ({ student_id: x.id, status: x.status })),
    })
    message.success('保存成功')
    await load()
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

async function exportExcel() {
  let url = '/api/attendance/export?day=' + encodeURIComponent(day.value)
  if (groupId.value) url += '&group_id=' + groupId.value
  const parts = day.value.split('-')
  const filename = parts.length === 3 ? `${parts[0]}年${parts[1]}月${parts[2]}日考勤报表.xlsx` : '考勤报表.xlsx'
  await downloadByUrl(url, filename, (m) => message.error(m))
}

watch(day, load)
watch(groupId, load)
onMounted(load)
</script>

<style scoped>
.card {
  background: var(--card);
  border-radius: 10px;
  border: 1px solid var(--border);
}
.card-pad {
  padding: 18px 20px;
}
.table-actions {
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
}
.seg {
  display: flex;
  gap: 8px;
  align-items: center;
}
.tool-row {
  display: flex;
  gap: 8px;
}
.muted {
  color: var(--muted-foreground);
}
.spacer {
  height: 12px;
}
</style>
