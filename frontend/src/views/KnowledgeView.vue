<template>
  <div class="card card-pad">
    <div class="table-actions">
      <div class="seg" style="flex: 1">
        <NInput
          v-model:value="searchQ"
          placeholder="搜索知识点…"
          clearable
          style="max-width: 320px"
        />
        <span class="muted" style="margin-left: 8px">
          <span v-for="l in relLegend" :key="l.label" style="margin-right: 12px">
            <span
              :style="{
                display: 'inline-block',
                width: 10,
                height: 10,
                borderRadius: 5,
                backgroundColor: l.color,
                marginRight: 4,
              }"
            ></span>
            {{ l.label }}
          </span>
        </span>
      </div>
      <div class="tool-row">
        <NButton v-if="selectedIds.length" type="error" ghost @click="deleteSelected">
          删除选中 ({{ selectedIds.length }})
        </NButton>
        <NButton type="primary" @click="openExtract">提取知识点</NButton>
      </div>
    </div>
    <div class="muted hint">Ctrl+点击多选，Ctrl+拖动框选；选中后点「删除选中」可批量删除</div>
    <div ref="graphRef" class="graph-container"></div>
    <div v-if="!graphData.nodes.length" class="empty-state">
      暂无知识图谱数据，请先点击「提取知识点」上传 PDF/图片 或粘贴文本。
    </div>
  </div>

  <NModal v-model:show="extractVisible" title="提取知识点" preset="dialog" style="width: 560px">
    <NRadioGroup v-model:value="extractMode" style="margin-bottom: 12px">
      <NRadio value="text">直接输入文本</NRadio>
      <NRadio value="pdf">上传 PDF 课本</NRadio>
      <NRadio value="image">上传课本图片</NRadio>
    </NRadioGroup>
    <div v-if="extractMode === 'text'">
      <NInput
        v-model:value="extractText"
        type="textarea"
        :rows="8"
        placeholder="粘贴课本内容或知识点描述…"
      />
    </div>
    <div v-else>
      <NButton @click="triggerFileSelect">选择 {{ extractMode === 'pdf' ? 'PDF' : '图片' }} 文件</NButton>
      <input
        ref="extractFileInput"
        type="file"
        :accept="extractMode === 'pdf' ? '.pdf' : 'image/*'"
        style="display: none"
        @change="onFileSelect"
      />
      <div v-if="extractFile" class="muted" style="margin-top: 8px">已选：{{ extractFile?.name }}</div>
    </div>
    <template #action>
      <NButton @click="extractVisible = false">取消</NButton>
      <NButton type="primary" :loading="extractLoading" @click="doExtract">开始分析提取</NButton>
    </template>
  </NModal>

  <NModal v-model:show="cardVisible" title="知识卡片" preset="dialog" style="width: 480px">
    <NDescriptions v-if="cardNode" :column="1" bordered>
      <NDescriptionsItem label="知识点">{{ cardNode.name }}</NDescriptionsItem>
      <NDescriptionsItem label="所属章节">{{ cardNode.chapter || '—' }}</NDescriptionsItem>
      <NDescriptionsItem label="定义">{{ cardNode.definition || '—' }}</NDescriptionsItem>
      <NDescriptionsItem label="案例">{{ cardNode.examples || '—' }}</NDescriptionsItem>
      <NDescriptionsItem label="备注">{{ cardNode.notes || '—' }}</NDescriptionsItem>
      <NDescriptionsItem label="创建时间">{{ cardNode.created_at || '—' }}</NDescriptionsItem>
    </NDescriptions>
    <template #action>
      <NButton type="error" ghost @click="deleteNode">删除该知识点</NButton>
      <NButton @click="cardVisible = false">关闭</NButton>
    </template>
  </NModal>
</template>

<script setup>
import { ref, reactive, watch, onMounted } from 'vue'
import {
  NInput,
  NButton,
  NRadioGroup,
  NRadio,
  NModal,
  NDescriptions,
  NDescriptionsItem,
} from 'naive-ui'
import { DataSet, Network } from 'vis-network/standalone'
import { axios, apiErrorMessage } from '../utils/api'
import { useMessage, useDialog } from 'naive-ui'

const message = useMessage()
const dialog = useDialog()

const loading = ref(false)
const searchQ = ref('')
const graphData = ref({ nodes: [], edges: [] })
const graphRef = ref(null)
const extractVisible = ref(false)
const extractMode = ref('text')
const extractText = ref('')
const extractFile = ref(null)
const extractLoading = ref(false)
const extractFileInput = ref(null)
const cardVisible = ref(false)
const cardNode = ref(null)
const selectedIds = ref([])

let networkInstance = null

const relLegend = [
  { color: '#a67c52', label: '包含关系' },
  { color: '#0ea5e9', label: '因果关系' },
]

async function loadGraph() {
  loading.value = true
  try {
    const params = {}
    if (searchQ.value) params.q = searchQ.value
    const r = await axios.get('/api/kg/graph', { params })
    graphData.value = r.data.data || { nodes: [], edges: [] }
    renderGraph()
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

function renderGraph() {
  const el = graphRef.value
  if (!el || typeof DataSet === 'undefined') return
  const g = graphData.value
  const rawNodes = JSON.parse(JSON.stringify(g.nodes || []))
  const rawEdges = JSON.parse(JSON.stringify(g.edges || []))

  const nodes = new DataSet(
    rawNodes.map((nd) => ({
      id: nd.id,
      label: nd.name,
      title: nd.definition || nd.name,
      color: nd.highlight ? { background: '#e8dcc8', border: '#a67c52' } : { background: '#f5f1e6', border: '#b3906f' },
      font: { size: nd.highlight ? 16 : 14 },
    }))
  )
  const edges = new DataSet(
    rawEdges.map((e) => ({
      id: e.id,
      from: e.from_id,
      to: e.to_id,
      label: e.rel_type || '包含关系',
      color: { color: '#93c5fd' },
    }))
  )

  if (networkInstance) {
    networkInstance.setData({ nodes, edges })
    selectedIds.value = []
    return
  }

  const net = new Network(
    el,
    { nodes, edges },
    {
      physics: { enabled: false },
      layout: {
        hierarchical: {
          enabled: true,
          direction: 'UD',
          sortMethod: 'directed',
          levelSeparation: 120,
          nodeSpacing: 80,
        },
      },
      interaction: {
        hover: true,
        zoomView: true,
        dragView: true,
        dragNodes: true,
        multiselect: true,
        selectConnectedEdges: false,
        selectOnNodes: true,
      },
      nodes: { shape: 'dot', size: 20 },
    }
  )

  net.on('click', (ev) => {
    const nodeIds = ev.nodes
    if (nodeIds?.[0] && nodeIds.length === 1) {
      const nd = rawNodes.find((x) => x.id === nodeIds[0])
      if (nd) {
        cardNode.value = nd
        cardVisible.value = true
      }
    }
    selectedIds.value = net.getSelectedNodes() || []
  })

  net.on('deselectNode', () => {
    selectedIds.value = net.getSelectedNodes() || []
  })
  net.on('selectNode', () => {
    selectedIds.value = net.getSelectedNodes() || []
  })
  net.on('select', () => {
    selectedIds.value = net.getSelectedNodes() || []
  })

  networkInstance = net
}

async function deleteNode() {
  if (!cardNode.value?.id) return
  dialog.warning({
    title: '删除确认',
    content: '确定删除该知识点？相关连线会一并删除。',
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await axios.delete('/api/kg/nodes/' + cardNode.value.id)
        message.success('已删除')
        cardVisible.value = false
        cardNode.value = null
        await loadGraph()
      } catch (err) {
        message.error(apiErrorMessage(err))
      }
    },
  })
}

async function deleteSelected() {
  const ids = selectedIds.value
  if (!ids?.length) return
  dialog.warning({
    title: '批量删除',
    content: `确定删除选中的 ${ids.length} 个知识点？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      try {
        await axios.post('/api/kg/nodes/batch-delete', { ids })
        message.success('已删除')
        selectedIds.value = []
        await loadGraph()
      } catch (err) {
        message.error(apiErrorMessage(err))
      }
    },
  })
}

function openExtract() {
  extractVisible.value = true
  extractMode.value = 'text'
  extractText.value = ''
  extractFile.value = null
}

async function doExtract() {
  if (extractMode.value === 'text' && !extractText.value.trim()) {
    message.warning('请输入或粘贴文本内容')
    return
  }
  if ((extractMode.value === 'pdf' || extractMode.value === 'image') && !extractFile.value) {
    message.warning('请选择文件')
    return
  }
  extractLoading.value = true
  try {
    let uploadId = null
    if (extractMode.value === 'pdf' || extractMode.value === 'image') {
      const fd = new FormData()
      fd.append('file', extractFile.value)
      const up = await axios.post('/api/kg/upload', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      uploadId = up.data.data.upload_id
    }
    await axios.post('/api/kg/extract', {
      text: extractMode.value === 'text' ? extractText.value : '',
      upload_id: uploadId,
    })
    message.success('提取成功')
    extractVisible.value = false
    await loadGraph()
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    extractLoading.value = false
  }
}

function triggerFileSelect() {
  extractFileInput.value?.click()
}

function onFileSelect(e) {
  const file = e.target.files?.[0]
  extractFile.value = file || null
  e.target.value = ''
}

onMounted(loadGraph)
watch(searchQ, () => loadGraph())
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
.hint {
  font-size: 12px;
  margin-bottom: 8px;
}
.graph-container {
  height: 420px;
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--card);
}
.empty-state {
  text-align: center;
  padding: 40px 0;
  color: var(--muted-foreground);
}
</style>
