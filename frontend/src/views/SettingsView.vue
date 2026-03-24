<template>
  <div class="grid-settings">
    <div class="card card-pad">
      <div class="section-title">个人信息设置</div>
      <div class="spacer-sm"></div>
      <NDescriptions :column="2" bordered>
        <NDescriptionsItem label="用户名">{{ me.username }}</NDescriptionsItem>
        <NDescriptionsItem label="注册时间">{{ me.created_at || '—' }}</NDescriptionsItem>
        <NDescriptionsItem label="邮箱">{{ me.email }}</NDescriptionsItem>
        <NDescriptionsItem label="最近登录">{{ me.last_login_at || '—' }}</NDescriptionsItem>
        <NDescriptionsItem label="手机号">{{ me.phone }}</NDescriptionsItem>
        <NDescriptionsItem label="—">—</NDescriptionsItem>
      </NDescriptions>
      <div class="spacer"></div>
      <div class="grid-2">
        <NFormItem label="任教科目">
          <NSelect
            v-model:value="me.subject"
            placeholder="请选择"
            :options="subjectOptions"
            style="width: 100%"
          />
        </NFormItem>
        <NFormItem label="年级">
          <NSelect
            v-model:value="me.grade"
            placeholder="请选择"
            :options="gradeOptions"
            style="width: 100%"
          />
        </NFormItem>
      </div>
      <NFormItem label="个人简介">
        <NInput v-model:value="me.bio" type="textarea" :rows="3" placeholder="介绍一下自己…" />
      </NFormItem>
      <div class="tool-row">
        <NButton @click="exportData">数据导出备份</NButton>
        <NButton type="primary" :loading="loading" @click="saveProfile">保存</NButton>
      </div>
    </div>

    <div class="right-col">
      <div class="card card-pad">
        <div class="section-title">修改密码</div>
        <div class="spacer-sm"></div>
        <NForm ref="pwdRef" :model="pwd" :rules="pwdRules" label-placement="top">
          <NFormItem path="old_password" label="原密码">
            <NInput v-model:value="pwd.old_password" type="password" show-password-on-click placeholder="原密码" />
          </NFormItem>
          <NFormItem path="new_password" label="新密码">
            <NInput v-model:value="pwd.new_password" type="password" show-password-on-click placeholder="新密码" />
          </NFormItem>
        </NForm>
        <NButton type="primary" :loading="loading" @click="changePassword">保存</NButton>
      </div>

      <div class="card card-pad">
        <div class="section-title">最近登录记录</div>
        <div class="spacer-sm"></div>
        <NDataTable
          :columns="recordColumns"
          :data="records"
          size="small"
          :max-height="240"
        />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import {
  NDescriptions,
  NDescriptionsItem,
  NForm,
  NFormItem,
  NInput,
  NSelect,
  NButton,
  NDataTable,
} from 'naive-ui'
import { axios, downloadByUrl, apiErrorMessage } from '../utils/api'
import { useMessage } from 'naive-ui'

const message = useMessage()

const loading = ref(false)
const meta = reactive({ subjects: [], grades: [] })
const me = reactive({
  username: '',
  email: '',
  phone: '',
  subject: '',
  grade: '',
  bio: '',
  created_at: '',
  last_login_at: '',
})
const records = ref([])
const pwdRef = ref()
const pwd = reactive({ old_password: '', new_password: '' })

const subjectOptions = computed(() =>
  meta.subjects.map((s) => ({ label: s, value: s }))
)
const gradeOptions = computed(() =>
  meta.grades.map((g) => ({ label: g, value: g }))
)

const pwdRules = {
  old_password: [{ required: true, message: '请输入原密码', trigger: 'blur' }],
  new_password: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    { min: 6, message: '新密码至少 6 位', trigger: 'blur' },
  ],
}

const recordColumns = [
  { title: '时间', key: 'login_at', minWidth: 160 },
  { title: 'IP', key: 'ip', width: 140 },
]

async function loadMeta() {
  const r = await axios.get('/api/meta')
  meta.subjects = r.data.data.subjects || []
  meta.grades = r.data.data.grades || []
}

async function loadMe() {
  const r = await axios.get('/api/me')
  Object.assign(me, r.data.data)
}

async function loadRecords() {
  const r = await axios.get('/api/account/login-records')
  records.value = r.data.data.items || []
}

async function saveProfile() {
  loading.value = true
  try {
    await axios.post('/api/account/profile', {
      subject: me.subject,
      grade: me.grade,
      bio: me.bio,
    })
    message.success('保存成功')
    await loadMe()
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

async function changePassword() {
  try {
    await pwdRef.value?.validate()
  } catch (_) {
    return
  }
  loading.value = true
  try {
    await axios.post('/api/account/password/change', { ...pwd })
    message.success('修改成功')
    pwd.old_password = ''
    pwd.new_password = ''
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

async function exportData() {
  await downloadByUrl('/api/account/export', '教师助手-数据备份.json', (m) => message.error(m))
}

onMounted(async () => {
  await loadMeta()
  await loadMe()
  await loadRecords()
})
</script>

<style scoped>
.grid-settings {
  display: grid;
  grid-template-columns: 1.2fr 1fr;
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
.grid-2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.tool-row {
  display: flex;
  gap: 8px;
}
.right-col {
  display: grid;
  gap: 12px;
}
</style>
