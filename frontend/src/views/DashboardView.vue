<template>
  <div>
    <div class="stat-row">
      <div class="card card-pad">
        <div class="muted">学生总数</div>
        <div class="stat-value">{{ summary.student_count }}</div>
      </div>
      <div class="card card-pad">
        <div class="muted">今日出勤率</div>
        <div class="stat-value">{{ summary.today_attendance_rate }}%</div>
      </div>
      <div class="card card-pad">
        <div class="muted">今日异常</div>
        <div class="stat-value">{{ summary.today_abnormal_count }}</div>
      </div>
      <div class="card card-pad">
        <div class="muted">待办提醒</div>
        <div class="stat-value">{{ summary.todo_pending }}</div>
      </div>
    </div>

    <div class="spacer"></div>

    <div class="grid-content">
      <div class="card card-pad">
        <div class="table-actions">
          <div class="section-title">考勤趋势</div>
          <NSelect
            v-model:value="trendPeriod"
            size="small"
            :options="trendOptions"
            style="width: 120px"
          />
        </div>
        <div class="chart-wrap">
          <canvas ref="chartRef"></canvas>
        </div>
      </div>
      <div class="card card-pad">
        <div class="section-title">待办提醒</div>
        <div class="muted" style="margin-top: 10px">
          {{ summary.todo_pending ? `共 ${summary.todo_pending} 项待办未完成` : '暂无待办可用时，可在"日历代办"创建。' }}
        </div>
        <div class="spacer-sm"></div>
        <NButton type="primary" @click="router.push({ name: 'todos' })">去日历代办</NButton>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, watch, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { NSelect, NButton } from 'naive-ui'
import {
  Chart,
  LinearScale,
  CategoryScale,
  LineController,
  LineElement,
  PointElement,
  Filler,
  Tooltip,
} from 'chart.js'

Chart.register(
  LinearScale,
  CategoryScale,
  LineController,
  LineElement,
  PointElement,
  Filler,
  Tooltip
)
import { axios, apiErrorMessage } from '../utils/api'
import { useMessage } from 'naive-ui'

const router = useRouter()
const message = useMessage()

const loading = ref(false)
const summary = reactive({
  student_count: 0,
  today_attendance_rate: 0,
  today_abnormal_count: 0,
  todo_pending: 0,
  score_count: 0,
})
const trendPeriod = ref('week')
const attendanceSeries = ref([])
const chartRef = ref(null)
let chart = null

const trendOptions = [
  { label: '最近一周', value: 'week' },
  { label: '最近一月', value: 'month' },
  { label: '今日', value: 'day' },
]

async function load() {
  loading.value = true
  try {
    const r = await axios.get('/api/dashboard/summary')
    Object.assign(summary, r.data.data)
    const s = await axios.get('/api/attendance/stats', { params: { period: trendPeriod.value } })
    attendanceSeries.value = s.data.data.series || []
    renderChart()
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

function renderChart() {
  const el = chartRef.value
  if (!el) return
  const labels = attendanceSeries.value.map((x) => x.day.slice(5))
  const data = attendanceSeries.value.map((x) => x.rate)
  if (chart) chart.destroy()
  chart = new Chart(el, {
    type: 'line',
    data: {
      labels,
      datasets: [
        {
          label: '出勤率(%)',
          data,
          borderColor: '#a67c52',
          backgroundColor: 'rgba(166, 124, 82, 0.15)',
          tension: 0.35,
          fill: true,
          pointRadius: 3,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        y: {
          suggestedMin: 0,
          suggestedMax: 100,
          ticks: { callback: (v) => v + '%' },
        },
      },
    },
  })
}

watch(trendPeriod, load)
onMounted(load)
</script>

<style scoped>
.stat-row {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
}
.card {
  background: var(--card);
  border-radius: 10px;
  border: 1px solid var(--border);
  box-shadow: 2px 3px 5px rgba(74, 63, 53, 0.12);
}
.card-pad {
  padding: 18px 20px;
}
.muted {
  color: var(--muted-foreground);
}
.stat-value {
  font-size: 28px;
  font-weight: 900;
  margin-top: 6px;
}
.spacer {
  height: 12px;
}
.spacer-sm {
  height: 10px;
}
.grid-content {
  display: grid;
  grid-template-columns: 2fr 1fr;
  gap: 12px;
}
.table-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.section-title {
  font-weight: 800;
}
.chart-wrap {
  height: 260px;
  margin-top: 8px;
}
@media (max-width: 900px) {
  .stat-row {
    grid-template-columns: repeat(2, 1fr);
  }
}
</style>
