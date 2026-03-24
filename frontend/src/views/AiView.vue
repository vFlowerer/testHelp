<template>
  <div class="grid-ai">
    <div class="card card-pad">
      <div class="section-title">AI 教学工具</div>
      <div class="spacer-sm"></div>
      <NRadioGroup v-model:value="tool" class="tool-radio-group">
        <NRadio v-for="t in tools" :key="t.key" :value="t.key">{{ t.name }}</NRadio>
      </NRadioGroup>
    </div>
    <div class="card card-pad">
      <div class="table-actions">
        <div class="section-title">生成参数</div>
        <NButton type="primary" :loading="loading" @click="generate">立即生成</NButton>
      </div>
      <div class="spacer-sm"></div>
      <NInput
        v-model:value="prompt"
        type="textarea"
        :rows="3"
        placeholder="请输入要生成的主题或需求…"
      />
      <div class="spacer"></div>
      <NDivider>生成结果</NDivider>
      <NInput
        v-model:value="output"
        type="textarea"
        :rows="12"
        placeholder="生成内容会显示在这里"
      />
      <div class="spacer"></div>
      <NDivider>历史记录</NDivider>
      <NTimeline>
        <NTimelineItem v-for="h in history" :key="h.id">
          <template #header>
            <span class="history-time">{{ h.created_at }}</span>
          </template>
          <div class="history-prompt">{{ h.prompt }}</div>
        </NTimelineItem>
      </NTimeline>
    </div>
  </div>
</template>

<script setup>
import { ref, watch, onMounted } from 'vue'
import {
  NRadioGroup,
  NRadio,
  NInput,
  NButton,
  NDivider,
  NTimeline,
  NTimelineItem,
} from 'naive-ui'
import { axios, apiErrorMessage } from '../utils/api'
import { useMessage } from 'naive-ui'

const message = useMessage()

const loading = ref(false)
const tools = ref([])
const tool = ref('lesson_plan')
const prompt = ref('')
const output = ref('')
const history = ref([])

async function loadTools() {
  const r = await axios.get('/api/ai/tools')
  tools.value = r.data.data.items || []
}

async function loadHistory() {
  const r = await axios.get('/api/ai/history', { params: { tool: tool.value } })
  history.value = r.data.data.items || []
}

async function generate() {
  if (!prompt.value.trim()) {
    message.warning('请输入需求')
    return
  }
  loading.value = true
  try {
    const r = await axios.post('/api/ai/generate', {
      tool: tool.value,
      prompt: prompt.value,
      params: {},
    })
    output.value = r.data.data.content || ''
    await loadHistory()
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  await loadTools()
  await loadHistory()
})
watch(tool, loadHistory)
</script>

<style scoped>
.grid-ai {
  display: grid;
  grid-template-columns: 320px 1fr;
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
.section-title {
  font-weight: 900;
}
.spacer {
  height: 12px;
}
.spacer-sm {
  height: 10px;
}
.table-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.tool-radio-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.history-time {
  font-size: 12px;
  color: var(--muted-foreground);
}
.history-prompt {
  font-weight: 800;
}
</style>
