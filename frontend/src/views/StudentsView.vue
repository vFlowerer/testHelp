<template>
  <div class="card card-pad">
    <div class="table-actions">
      <div class="seg" style="min-width: 260px; flex: 1">
        <NInput
          v-model:value="q"
          placeholder="搜索姓名、学号…"
          clearable
          style="max-width: 380px"
          @keyup.enter="load"
        />
        <NSelect
          v-model:value="gender"
          placeholder="性别"
          clearable
          :options="genderOptions"
          style="width: 120px"
        />
        <NSelect
          v-model:value="groupId"
          placeholder="按班级筛选"
          clearable
          :options="groupOptions"
          style="width: 140px"
        />
        <NButton type="primary" ghost @click="load">查询</NButton>
      </div>
      <div class="tool-row">
        <NDropdown :options="excelOptions" @select="onExcelSelect">
          <NButton>Excel 操作 ▼</NButton>
        </NDropdown>
        <NButton @click="triggerImport">批量导入</NButton>
        <input
          ref="importInput"
          type="file"
          accept=".xlsx"
          style="display: none"
          @change="onImportChange"
        />
        <NButton @click="classDialogVisible = true">新建班级</NButton>
        <NButton type="primary" @click="openCreate">添加学生</NButton>
      </div>
    </div>

    <div class="toolbar-divider"></div>
    <div class="table-actions view-toolbar">
      <div class="seg">
        <NRadioGroup v-model:value="viewMode" name="viewMode">
          <NRadio value="table">列表</NRadio>
          <NRadio value="card">卡片</NRadio>
        </NRadioGroup>
        <NButton type="error" :disabled="!checkedRowKeys.length" @click="batchRemove">批量删除</NButton>
      </div>
      <div class="muted">支持单个录入与 Excel 批量导入</div>
    </div>

    <div class="spacer"></div>

    <NDataTable
      v-if="viewMode === 'table'"
      :columns="columns"
      :data="items"
      :loading="loading"
      :row-key="(row) => row.id"
      :checked-row-keys="checkedRowKeys"
      @update:checked-row-keys="checkedRowKeys = $event"
    />

    <TransitionGroup v-else name="stagger" tag="div" class="student-cards">
      <div v-for="s in items" :key="s.id" class="card card-hover student-card">
        <div class="student-card-header">
          <div class="student-avatar">{{ (s.name || '?')[0] }}</div>
          <div class="student-card-title">
            <span class="student-name">{{ s.name }}</span>
            <NTag size="small" type="info">{{ s.group_name }}</NTag>
          </div>
        </div>
        <div class="student-card-body">
          <div class="muted"><span class="label">学号</span>{{ s.student_no }}</div>
          <div class="muted"><span class="label">联系方式</span>{{ s.contact || '—' }}</div>
          <div class="muted"><span class="label">家长</span>{{ s.parent_name || '—' }} {{ s.parent_phone || '' }}</div>
        </div>
        <div class="student-card-footer">
          <NButton size="small" @click="openEdit(s)">编辑</NButton>
          <NButton size="small" type="error" ghost @click="remove(s)">删除</NButton>
        </div>
      </div>
    </TransitionGroup>
  </div>

  <NModal v-model:show="dialogVisible" :title="dialogMode === 'create' ? '添加学生' : '编辑学生'" preset="dialog" style="width: 520px">
    <NForm ref="formRef" :model="form" :rules="rules" label-placement="top">
      <div class="grid-2">
        <NFormItem path="name" label="姓名">
          <NInput v-model:value="form.name" placeholder="请输入姓名" />
        </NFormItem>
        <NFormItem path="student_no" label="学号">
          <NInput v-model:value="form.student_no" placeholder="请输入学号" />
        </NFormItem>
      </div>
      <div class="grid-2">
        <NFormItem label="性别">
          <NSelect v-model:value="form.gender" placeholder="请选择" :options="genderOptions" style="width: 100%" />
        </NFormItem>
        <NFormItem path="group_id" label="班级">
          <NSelect
            v-model:value="form.group_id"
            placeholder="请选择（需先创建班级）"
            clearable
            :options="groupOptionsForm"
            style="width: 100%"
          />
        </NFormItem>
      </div>
      <NFormItem label="联系方式">
        <NInput v-model:value="form.contact" placeholder="手机号/备注…" />
      </NFormItem>
      <div class="grid-2">
        <NFormItem label="家长姓名">
          <NInput v-model:value="form.parent_name" placeholder="可不填" />
        </NFormItem>
        <NFormItem label="家长联系方式">
          <NInput v-model:value="form.parent_phone" placeholder="可不填" />
        </NFormItem>
      </div>
    </NForm>
    <template #action>
      <NButton @click="dialogVisible = false">取消</NButton>
      <NButton type="primary" :loading="loading" @click="submit">保存</NButton>
    </template>
  </NModal>

  <NModal v-model:show="classDialogVisible" title="新建班级" preset="dialog" style="width: 400px">
    <p class="muted">班级名称由您自定义，如：一班、二班、高一3班 等</p>
    <NInput
      v-model:value="newClassName"
      placeholder="请输入班级名称"
      style="margin-top: 12px"
      @keyup.enter="createClass"
    />
    <template #action>
      <NButton @click="classDialogVisible = false">取消</NButton>
      <NButton type="primary" @click="createClass">创建</NButton>
    </template>
  </NModal>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { NInput, NSelect, NButton, NDataTable, NTag, NRadioGroup, NRadio, NDropdown, NForm, NFormItem, NModal, useMessage, useDialog } from 'naive-ui'
import { axios, downloadByUrl, apiErrorMessage } from '../utils/api'

const message = useMessage()
const dialog = useDialog()

const loading = ref(false)
const q = ref('')
const gender = ref('')
const groupId = ref('')
const groups = ref([])
const viewMode = ref('table')
const items = ref([])
const checkedRowKeys = ref([])
const importInput = ref(null)

const dialogVisible = ref(false)
const dialogMode = ref('create')
const formRef = ref()
const form = reactive({
  id: null,
  name: '',
  student_no: '',
  gender: '未知',
  contact: '',
  parent_name: '',
  parent_phone: '',
  group_id: null,
})
const rules = {
  name: [{ required: true, message: '请输入学生姓名', trigger: 'blur' }],
  student_no: [{ required: true, message: '请输入学号', trigger: 'blur' }],
  group_id: [{ required: true, message: '请选择班级', trigger: 'change' }],
}

const classDialogVisible = ref(false)
const newClassName = ref('')

const genderOptions = [
  { label: '男', value: '男' },
  { label: '女', value: '女' },
  { label: '未知', value: '未知' },
]
const groupOptions = computed(() =>
  groups.value.map((g) => ({ label: g.name, value: String(g.id) }))
)
const groupOptionsForm = computed(() =>
  groups.value.map((g) => ({ label: g.name, value: g.id }))
)
const excelOptions = [
  { label: '下载模板', key: 'template' },
  { label: '导出学生数据', key: 'export' },
]

const columns = [
  { type: 'selection', options: ['all'] },
  { title: '姓名', key: 'name', minWidth: 100 },
  { title: '学号', key: 'student_no', minWidth: 90 },
  { title: '班级', key: 'group_name', width: 100 },
  { title: '性别', key: 'gender', width: 80 },
  { title: '联系方式', key: 'contact', minWidth: 140 },
  { title: '家长联系方式', key: 'parent_phone', minWidth: 140 },
  {
    title: '操作',
    key: 'actions',
    width: 170,
    render: (row) => [
      h(NButton, { size: 'small', onClick: () => openEdit(row) }, () => '编辑'),
      h(NButton, { size: 'small', type: 'error', onClick: () => remove(row) }, () => '删除'),
    ],
  },
]

import { h } from 'vue'

async function createClass() {
  const name = newClassName.value.trim()
  if (!name) {
    message.warning('请输入班级名称')
    return
  }
  try {
    await axios.post('/api/student-groups', { name })
    message.success('创建成功')
    classDialogVisible.value = false
    newClassName.value = ''
    await loadGroups()
  } catch (err) {
    message.error(apiErrorMessage(err))
  }
}

async function loadGroups() {
  const r = await axios.get('/api/student-groups')
  groups.value = r.data.data.items || []
}

async function load() {
  loading.value = true
  try {
    await loadGroups()
    const r = await axios.get('/api/students', {
      params: {
        q: q.value || undefined,
        gender: gender.value || undefined,
        group_id: groupId.value || undefined,
      },
    })
    items.value = r.data.data.items || []
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

function openCreate() {
  dialogMode.value = 'create'
  Object.assign(form, {
    id: null,
    name: '',
    student_no: '',
    gender: '未知',
    contact: '',
    parent_name: '',
    parent_phone: '',
    group_id: null,
  })
  dialogVisible.value = true
}

function openEdit(row) {
  dialogMode.value = 'edit'
  Object.assign(form, {
    id: row.id,
    name: row.name,
    student_no: row.student_no,
    gender: row.gender,
    contact: row.contact,
    parent_name: row.parent_name,
    parent_phone: row.parent_phone,
    group_id: row.group_id,
  })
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
    if (dialogMode.value === 'create') await axios.post('/api/students', { ...form })
    else await axios.put('/api/students/' + form.id, { ...form })
    message.success('保存成功')
    dialogVisible.value = false
    await load()
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

async function remove(row) {
  dialog.warning({
    title: '二次确认',
    content: '确认删除该学生？',
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      await axios.delete('/api/students/' + row.id)
      message.success('删除成功')
      await load()
    },
  })
}

async function batchRemove() {
  if (!checkedRowKeys.value.length) return
  dialog.warning({
    title: '二次确认',
    content: `确认删除选中的 ${checkedRowKeys.value.length} 名学生？`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: async () => {
      await axios.post('/api/students/batch-delete', {
        ids: checkedRowKeys.value,
      })
      message.success('批量删除成功')
      checkedRowKeys.value = []
      await load()
    },
  })
}

function onExcelSelect(key) {
  if (key === 'template') downloadTemplate()
  else if (key === 'export') exportExcel()
}

async function downloadTemplate() {
  await downloadByUrl('/api/students/template', '学生管理模板.xlsx', (m) => message.error(m))
}

async function exportExcel() {
  await downloadByUrl('/api/students/export', '学生信息导出.xlsx', (m) => message.error(m))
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
    const r = await axios.post('/api/students/import', fd, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
    const data = r.data.data
    const msg = `导入完成：新增 ${data.created} 条，跳过 ${data.skipped} 条`
    if (data.errors?.length) message.warning(msg + `（有 ${data.errors.length} 条错误）`)
    else message.success(msg)
    await load()
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
  e.target.value = ''
}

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
.toolbar-divider {
  height: 1px;
  background: linear-gradient(90deg, transparent, var(--border), transparent);
  margin: 12px 0;
}
.muted {
  color: var(--muted-foreground);
}
.spacer {
  height: 10px;
}
.grid-2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.student-cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 14px;
}
.student-card {
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.card-hover:hover {
  box-shadow: 0 4px 16px rgba(74, 63, 53, 0.12);
}
.student-card-header {
  display: flex;
  align-items: center;
  gap: 12px;
}
.student-avatar {
  width: 42px;
  height: 42px;
  border-radius: 10px;
  background: linear-gradient(135deg, #b3906f 0%, #a67c52 100%);
  color: var(--primary-foreground);
  font-weight: 700;
  font-size: 18px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.student-card-title {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.student-name {
  font-weight: 700;
  font-size: 15px;
  color: var(--foreground);
}
.student-card-body {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
}
.student-card-body .label {
  color: var(--muted-foreground);
  margin-right: 6px;
  min-width: 56px;
  display: inline-block;
}
.student-card-footer {
  display: flex;
  gap: 8px;
  margin-top: auto;
  padding-top: 10px;
  border-top: 1px dashed var(--border);
}
.stagger-move,
.stagger-enter-active,
.stagger-leave-active {
  transition: all 0.3s ease;
}
.stagger-enter-from,
.stagger-leave-to {
  opacity: 0;
  transform: translateY(10px);
}
.stagger-leave-active {
  position: absolute;
}
</style>
