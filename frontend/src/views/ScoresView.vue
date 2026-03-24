<template>
  <div>
    <div class="grid-scores">
      <div class="card card-pad">
        <div class="table-actions">
          <div class="seg" style="flex: 1; min-width: 280px">
            <NSelect
              v-model:value="examId"
              placeholder="选择考试（用于统计）"
              clearable
              :options="examOptions"
              :render-label="(o) => truncateLabel(o.label, 5)"
              style="width: 200px"
            />
            <NSelect
              v-model:value="groupId"
              placeholder="按班级筛选"
              clearable
              :options="groupOptions"
              :render-label="(o) => truncateLabel(o.label, 5)"
              style="width: 120px"
            />
            <NInput
              v-model:value="q"
              placeholder="搜索姓名、学号…"
              clearable
              style="max-width: 260px"
              @keyup.enter="loadScores"
            />
            <NButton @click="loadScores">查询</NButton>
          </div>
          <div class="tool-row">
            <NButton @click="triggerImport">Excel 导入</NButton>
            <input
              ref="importInput"
              type="file"
              accept=".xlsx"
              style="display: none"
              @change="onImportChange"
            />
            <NButton @click="downloadTemplate">下载模板</NButton>
            <NButton @click="examFormVisible = true">创建考试</NButton>
            <NButton type="primary" @click="openScoreDialog">录入成绩</NButton>
          </div>
        </div>

        <div class="spacer"></div>
        <NDataTable :columns="scoreColumns" :data="items" :loading="loading" />
      </div>

      <div class="card card-pad">
        <div class="section-title">成绩分析</div>
        <div class="spacer-sm"></div>
        <div class="stat-label">及格率</div>
        <div class="stat-num">{{ stats.pass_rate }}%</div>
        <div class="stats-grid">
          <div>
            <div class="stat-label">平均分</div>
            <div class="stat-num-sm">{{ stats.avg }}</div>
          </div>
          <div>
            <div class="stat-label">最高分</div>
            <div class="stat-num-sm">{{ stats.max }}</div>
          </div>
          <div>
            <div class="stat-label">最低分</div>
            <div class="stat-num-sm">{{ stats.min }}</div>
          </div>
          <div>
            <div class="stat-label">人数</div>
            <div class="stat-num-sm">{{ stats.count }}</div>
          </div>
        </div>
        <div class="spacer"></div>
        <div class="section-title">分数分布</div>
        <div class="chart-wrap">
          <canvas ref="chartRef"></canvas>
        </div>
      </div>
    </div>
  </div>

  <NModal v-model:show="dialogVisible" title="录入成绩" preset="dialog" style="width: 520px">
    <NForm ref="scoreFormRef" :model="scoreForm" :rules="scoreRules" label-placement="top">
      <NFormItem path="exam_id" label="考试">
        <NSelect
          v-model:value="scoreForm.exam_id"
          placeholder="请选择"
          filterable
          :options="examOptions"
          style="width: 100%"
        />
      </NFormItem>
      <NFormItem path="student_id" label="学生">
        <NSelect
          v-model:value="scoreForm.student_id"
          placeholder="请选择"
          filterable
          :options="studentOptions"
          style="width: 100%"
        />
      </NFormItem>
      <NFormItem path="score" label="分数">
        <NInput v-model:value="scoreForm.score" placeholder="例如：95" />
      </NFormItem>
    </NForm>
    <template #action>
      <NButton @click="dialogVisible = false">取消</NButton>
      <NButton type="primary" :loading="loading" @click="submitScore">保存</NButton>
    </template>
  </NModal>

  <NModal v-model:show="examFormVisible" title="创建考试" preset="dialog" style="width: 520px">
    <NForm ref="examFormRef" :model="examForm" :rules="examRules" label-placement="top">
      <NFormItem path="name" label="考试名称">
        <NInput v-model:value="examForm.name" placeholder="例如：期中考试" />
      </NFormItem>
      <NFormItem path="subject" label="科目">
        <NSelect
          v-model:value="examForm.subject"
          placeholder="请选择"
          :options="subjectOptions"
          style="width: 100%"
        />
      </NFormItem>
      <NFormItem path="exam_date" label="日期">
        <NDatePicker
          v-model:formatted-value="examForm.exam_date"
          type="date"
          value-format="yyyy-MM-dd"
          style="width: 100%"
        />
      </NFormItem>
    </NForm>
    <template #action>
      <NButton @click="examFormVisible = false">取消</NButton>
      <NButton type="primary" :loading="loading" @click="createExam">保存</NButton>
    </template>
  </NModal>
</template>

<script setup>
import { ref, reactive, computed, watch, onMounted } from 'vue'
import {
  NSelect,
  NInput,
  NButton,
  NDataTable,
  NForm,
  NFormItem,
  NModal,
  NDatePicker,
} from 'naive-ui'
import {
  Chart,
  LinearScale,
  CategoryScale,
  BarController,
  BarElement,
  Tooltip,
} from 'chart.js'

Chart.register(
  LinearScale,
  CategoryScale,
  BarController,
  BarElement,
  Tooltip
)
import { axios, downloadByUrl, apiErrorMessage } from '../utils/api'
import { useMessage } from 'naive-ui'

const message = useMessage()

const loading = ref(false)
const meta = reactive({ subjects: [] })
const exams = ref([])
const examId = ref('')
const groupId = ref('')
const q = ref('')
const groups = ref([])
const items = ref([])
const stats = reactive({
  count: 0,
  avg: 0,
  max: 0,
  min: 0,
  pass_rate: 0,
  distribution: [],
})
const chartRef = ref(null)
const importInput = ref(null)
let chart = null

const dialogVisible = ref(false)
const scoreFormRef = ref()
const scoreForm = reactive({ exam_id: '', student_id: '', score: '' })
const students = ref([])
const examFormVisible = ref(false)
const examFormRef = ref()
const examForm = reactive({
  name: '',
  subject: '',
  exam_date: new Date().toISOString().slice(0, 10),
})

function truncateLabel(text, maxLen = 5) {
  if (!text || text.length <= maxLen) return text
  return text.slice(0, maxLen) + '…'
}
const examOptions = computed(() =>
  exams.value.map((e) => ({
    label: `${e.name}（${e.subject}）`,
    value: String(e.id),
  }))
)
const groupOptions = computed(() =>
  groups.value.map((g) => ({ label: g.name, value: String(g.id) }))
)
const subjectOptions = computed(() =>
  meta.subjects.map((s) => ({ label: s, value: s }))
)
const studentOptions = computed(() =>
  students.value.map((s) => ({
    label: `${s.name}（${s.student_no}）`,
    value: String(s.id),
  }))
)

const scoreColumns = [
  { title: '学生姓名', key: 'student_name', minWidth: 100 },
  { title: '学号', key: 'student_no', minWidth: 100 },
  { title: '班级', key: 'group_name', width: 90 },
  { title: '考试名称', key: 'exam_name', minWidth: 120 },
  { title: '科目', key: 'subject', width: 100 },
  { title: '分数', key: 'score', width: 90 },
  { title: '日期', key: 'exam_date', width: 120 },
]

const scoreRules = {
  exam_id: [{ required: true, message: '请选择考试', trigger: 'change' }],
  student_id: [{ required: true, message: '请选择学生', trigger: 'change' }],
  score: [{ required: true, message: '请输入分数', trigger: 'blur' }],
}
const examRules = {
  name: [{ required: true, message: '请输入考试名称', trigger: 'blur' }],
  subject: [{ required: true, message: '请选择科目', trigger: 'change' }],
  exam_date: [{ required: true, message: '请选择日期', trigger: 'change' }],
}

async function loadMeta() {
  const r = await axios.get('/api/meta')
  meta.subjects = r.data.data.subjects || []
}

async function loadExams() {
  const r = await axios.get('/api/exams')
  exams.value = r.data.data.items || []
}

async function loadGroups() {
  const r = await axios.get('/api/student-groups')
  groups.value = r.data.data.items || []
}

async function loadStudents() {
  const r = await axios.get('/api/students')
  students.value = r.data.data.items || []
}

async function loadScores() {
  loading.value = true
  try {
    const r = await axios.get('/api/scores', {
      params: {
        exam_id: examId.value || undefined,
        group_id: groupId.value || undefined,
        q: q.value || undefined,
      },
    })
    items.value = r.data.data.items || []
    if (examId.value) {
      const s = await axios.get('/api/scores/stats', {
        params: { exam_id: examId.value },
      })
      Object.assign(stats, s.data.data)
      renderChart()
    } else {
      Object.assign(stats, {
        count: 0,
        avg: 0,
        max: 0,
        min: 0,
        pass_rate: 0,
        distribution: [],
      })
      if (chart) chart.destroy()
    }
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

function renderChart() {
  const el = chartRef.value
  if (!el) return
  const labels = (stats.distribution || []).map((x) => x.range)
  const data = (stats.distribution || []).map((x) => x.count)
  if (chart) chart.destroy()
  chart = new Chart(el, {
    type: 'bar',
    data: {
      labels,
      datasets: [{ data, backgroundColor: 'rgba(166, 124, 82, 0.65)' }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
    },
  })
}

function openScoreDialog() {
  scoreForm.exam_id = examId.value || ''
  scoreForm.student_id = ''
  scoreForm.score = ''
  dialogVisible.value = true
}

async function submitScore() {
  try {
    await scoreFormRef.value?.validate()
  } catch (_) {
    return
  }
  loading.value = true
  try {
    await axios.post('/api/scores', { ...scoreForm })
    message.success('保存成功')
    dialogVisible.value = false
    await loadScores()
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

async function createExam() {
  try {
    await examFormRef.value?.validate()
  } catch (_) {
    return
  }
  loading.value = true
  try {
    const r = await axios.post('/api/exams', { ...examForm })
    message.success('创建成功')
    examFormVisible.value = false
    await loadExams()
    examId.value = String(r.data.data.id)
    await loadScores()
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

async function downloadTemplate() {
  await downloadByUrl('/api/scores/template', '成绩管理模板.xlsx', (m) => message.error(m))
}

function triggerImport() {
  importInput.value?.click()
}

async function onImportChange(e) {
  const file = e.target.files?.[0]
  if (!file) return
  const fd = new FormData()
  fd.append('file', file)
  loading.value = true
  try {
    const r = await axios.post('/api/scores/import', fd, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    const data = r.data.data
    const msg = `导入完成：写入 ${data.created} 条，跳过 ${data.skipped} 条`
    if (data.errors?.length) message.warning(msg + `（有 ${data.errors.length} 条错误）`)
    else message.success(msg)
    await loadExams()
    await loadScores()
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
  e.target.value = ''
}

onMounted(async () => {
  await loadMeta()
  await loadGroups()
  await loadStudents()
  await loadExams()
  await loadScores()
})
watch(examId, loadScores)
watch(groupId, loadScores)
</script>

<style scoped>
.grid-scores {
  display: grid;
  grid-template-columns: 2fr 1fr;
  gap: 12px;
}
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
.spacer {
  height: 12px;
}
.spacer-sm {
  height: 10px;
}
.section-title {
  font-weight: 800;
}
.stat-label {
  font-size: 12px;
  color: var(--muted-foreground);
}
.stat-num {
  font-size: 24px;
  font-weight: 700;
}
.stat-num-sm {
  font-size: 18px;
  font-weight: 700;
}
.stats-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  margin-top: 10px;
}
.chart-wrap {
  height: 220px;
  margin-top: 8px;
}
</style>
