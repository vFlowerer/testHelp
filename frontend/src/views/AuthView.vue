<template>
  <div class="wrap">
    <div class="auth-card">
      <div class="card-head">
        <div class="title">教师助手</div>
        <div class="sub">{{ headSubtitle }}</div>
      </div>
      <div class="card-body">
        <NForm
          v-if="mode === 'login'"
          ref="loginFormRef"
          :model="loginForm"
          :rules="loginRules"
          label-placement="top"
          @submit.prevent="submitLogin"
        >
          <NFormItem path="username" label="用户名">
            <NInput v-model:value="loginForm.username" placeholder="用户名" clearable />
          </NFormItem>
          <NFormItem path="password" label="密码">
            <NInput v-model:value="loginForm.password" type="password" show-password-on-click placeholder="密码" />
          </NFormItem>
          <div class="form-actions">
            <NCheckbox v-model:checked="loginForm.remember">记住我</NCheckbox>
            <NButton text type="primary" @click="goReset">忘记密码？</NButton>
          </div>
          <NButton type="primary" block :loading="loading" attr-type="submit">登录</NButton>
          <div class="foot">还没有账号？ <a href="javascript:;" @click.prevent="goRegister">立即注册</a></div>
        </NForm>

        <NForm
          v-else-if="mode === 'register'"
          ref="registerFormRef"
          :model="registerForm"
          :rules="registerRules"
          label-placement="top"
          @submit.prevent="submitRegister"
        >
          <NFormItem path="username" label="用户名">
            <NInput v-model:value="registerForm.username" placeholder="用户名" clearable />
          </NFormItem>
          <NFormItem path="password" label="密码">
            <NInput v-model:value="registerForm.password" type="password" show-password-on-click placeholder="密码" />
          </NFormItem>
          <NFormItem path="email" label="邮箱">
            <NInput v-model:value="registerForm.email" placeholder="邮箱" clearable />
          </NFormItem>
          <NFormItem path="phone" label="手机号">
            <NInput v-model:value="registerForm.phone" placeholder="手机号" clearable />
          </NFormItem>
          <div class="grid-2">
            <NFormItem path="subject" label="任教科目">
              <NSelect v-model:value="registerForm.subject" placeholder="任教科目" filterable clearable :options="subjectOptions" />
            </NFormItem>
            <NFormItem path="grade" label="年级">
              <NSelect v-model:value="registerForm.grade" placeholder="年级" filterable clearable :options="gradeOptions" />
            </NFormItem>
          </div>
          <NFormItem label="个人简介（可选）">
            <NInput v-model:value="registerForm.bio" type="textarea" :rows="2" placeholder="个人简介（可选）" />
          </NFormItem>
          <NButton type="primary" block :loading="loading" attr-type="submit">注册</NButton>
          <div class="foot">已有账号？ <a href="javascript:;" @click.prevent="goLogin">立即登录</a></div>
        </NForm>

        <template v-else>
          <NForm v-if="resetMode === 'request'" label-placement="top" @submit.prevent="requestResetCode">
            <NFormItem label="手机号或邮箱">
              <NInput v-model:value="resetForm.account" placeholder="请输入手机号或邮箱" clearable />
            </NFormItem>
            <NButton type="primary" block :loading="loading" attr-type="submit">获取验证码</NButton>
            <div class="foot">想起来了？ <a href="javascript:;" @click.prevent="goLogin">返回登录</a></div>
          </NForm>

          <NForm
            v-else
            ref="resetFormRef"
            :model="resetForm"
            :rules="resetRules"
            label-placement="top"
            @submit.prevent="confirmReset"
          >
            <NAlert v-if="demoCode" type="info" style="margin-bottom:10px;">
              演示环境：验证码会直接返回。本次验证码：<b>{{ demoCode }}</b>
            </NAlert>
            <NFormItem path="account" label="手机号或邮箱">
              <NInput v-model:value="resetForm.account" placeholder="请输入手机号或邮箱" clearable />
            </NFormItem>
            <NFormItem path="code" label="验证码">
              <NInput v-model:value="resetForm.code" placeholder="请输入验证码" clearable />
            </NFormItem>
            <NFormItem path="new_password" label="新密码">
              <NInput v-model:value="resetForm.new_password" type="password" show-password-on-click placeholder="请输入新密码" />
            </NFormItem>
            <NButton type="primary" block :loading="loading" attr-type="submit">重置密码</NButton>
            <div class="foot"><a href="javascript:;" @click.prevent="goLogin">返回登录</a></div>
          </NForm>
        </template>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import {
  NForm,
  NFormItem,
  NInput,
  NButton,
  NCheckbox,
  NSelect,
  NAlert,
  useMessage,
} from 'naive-ui'
import { setToken, axios, apiErrorMessage } from '../utils/api'
import { TOKEN_KEY, REMEMBER_KEY } from '../utils/api'

const router = useRouter()
const message = useMessage()

const mode = ref('login')
const loading = ref(false)
const meta = reactive({ subjects: [], grades: [] })
const loginFormRef = ref()
const registerFormRef = ref()
const resetFormRef = ref()

const loginForm = reactive({ username: '', password: '', remember: false })
const registerForm = reactive({
  username: '',
  password: '',
  email: '',
  phone: '',
  subject: '',
  grade: '',
  bio: '',
})
const resetForm = reactive({ account: '', code: '', new_password: '' })
const resetMode = ref('request')
const demoCode = ref('')

const subjectOptions = computed(() => meta.subjects.map((s) => ({ label: s, value: s })))
const gradeOptions = computed(() => meta.grades.map((g) => ({ label: g, value: g })))

const headSubtitle = computed(() => {
  if (mode.value === 'login') return '欢迎回来，请登录您的账号'
  if (mode.value === 'register') return '立即注册，开启数字化教学'
  return '通过手机号或邮箱重置密码'
})

const loginRules = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}
const registerRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { min: 2, message: '用户名至少 2 个字符', trigger: 'blur' },
  ],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 6, message: '密码至少 6 位', trigger: 'blur' },
  ],
  email: [
    { required: true, message: '请输入邮箱', trigger: 'blur' },
    {
      validator: (_, v) => !v || String(v).includes('@'),
      message: '请在电子邮件地址中包含@',
      trigger: 'blur',
    },
  ],
  phone: [
    { required: true, message: '请输入手机号', trigger: 'blur' },
    { pattern: /^1\d{10}$/, message: '请输入正确的手机号（11 位，以 1 开头）', trigger: 'blur' },
  ],
  subject: [{ required: true, message: '请选择任教科目', trigger: 'change' }],
  grade: [{ required: true, message: '请选择年级', trigger: 'change' }],
}
const resetRules = {
  account: [{ required: true, message: '请输入手机号或邮箱', trigger: 'blur' }],
  code: [{ required: true, message: '请输入验证码', trigger: 'blur' }],
  new_password: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    { min: 6, message: '新密码至少 6 位', trigger: 'blur' },
  ],
}

async function loadMeta() {
  const res = await axios.get('/api/meta')
  meta.subjects = res.data.data.subjects || []
  meta.grades = res.data.data.grades || []
}

async function submitLogin() {
  try {
    await loginFormRef.value?.validate()
    loading.value = true
    const res = await axios.post('/api/auth/login', {
      username: loginForm.username,
      password: loginForm.password,
      remember: !!loginForm.remember,
    })
    const data = res.data.data
    setToken(data.token)
    localStorage.setItem(REMEMBER_KEY, loginForm.remember ? '1' : '0')
    message.success('登录成功')
    router.replace({ name: 'dashboard' })
  } catch (err) {
    if (err?.message) message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

async function submitRegister() {
  try {
    await registerFormRef.value?.validate()
    loading.value = true
    await axios.post('/api/auth/register', { ...registerForm })
    message.success('注册成功，请登录')
    mode.value = 'login'
    loginForm.username = registerForm.username
    loginForm.password = ''
  } catch (err) {
    if (err?.message) message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

async function requestResetCode() {
  loading.value = true
  try {
    const res = await axios.post('/api/account/password/reset/request', { account: resetForm.account })
    demoCode.value = res.data.data.code || ''
    resetMode.value = 'confirm'
    message.success('验证码已发送（演示环境直接返回）')
  } catch (err) {
    message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

async function confirmReset() {
  try {
    await resetFormRef.value?.validate()
    loading.value = true
    await axios.post('/api/account/password/reset/confirm', { ...resetForm })
    message.success('重置成功，请登录')
    mode.value = 'login'
    resetMode.value = 'request'
    resetForm.code = ''
    resetForm.new_password = ''
    demoCode.value = ''
  } catch (err) {
    if (err?.message) message.error(apiErrorMessage(err))
  } finally {
    loading.value = false
  }
}

function goRegister() {
  mode.value = 'register'
}
function goLogin() {
  mode.value = 'login'
}
function goReset() {
  mode.value = 'reset'
  resetMode.value = 'request'
}

onMounted(loadMeta)
</script>

<style scoped>
.wrap {
  min-height: 100%;
  display: grid;
  place-items: center;
  padding: 28px 16px;
}
.auth-card {
  width: 400px;
  max-width: 92vw;
  border-radius: 12px;
  background: var(--card);
  border: 1px solid var(--border);
  overflow: hidden;
}
.card-head {
  background: var(--primary);
  color: var(--primary-foreground);
  padding: 24px 20px;
  text-align: center;
}
.card-head .title {
  font-size: 24px;
  font-weight: 600;
}
.card-head .sub {
  margin-top: 4px;
  font-size: 13px;
  opacity: 0.9;
}
.card-body {
  padding: 20px 24px;
}
.form-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: -6px 0 10px;
}
.grid-2 {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
}
.foot {
  margin-top: 12px;
  text-align: center;
  font-size: 13px;
  color: var(--muted-foreground);
}
.foot a {
  color: var(--primary);
  text-decoration: none;
}
.foot a:hover {
  text-decoration: underline;
}
</style>
