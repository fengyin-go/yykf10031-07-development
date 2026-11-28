<template>
  <section class="page" :data-module="meta.key">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">{{ meta.desc }}</p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="open-create" type="button" @click="openCreate">
          登记{{ meta.entity }}
        </button>
        <button class="btn" data-testid="export" type="button" @click="exportRows">
          导出{{ meta.name }}清单
        </button>
      </div>
    </header>

    <div class="stat-row">
      <article v-for="item in stats" :key="item.label" class="stat-card">
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value }}</strong>
      </article>
    </div>

    <p class="status-legend">
      <span v-for="item in statusSummary" :key="item.status" class="legend-item">
        {{ item.status }}：{{ item.count }}
      </span>
    </p>

    <form class="filter-bar" @submit.prevent="reload">
      <label v-for="field in filterFields" :key="field" class="filter-item">
        <span>{{ field }}</span>
        <input v-model="filters[field]" :data-testid="`filter-${field}`" :placeholder="`按${field}检索`" />
      </label>
      <button class="btn" data-testid="query" type="submit">查询</button>
      <button class="btn ghost" data-testid="reset" type="button" @click="resetFilters">重置条件</button>
    </form>

    <!-- 跨模块联动面板：按模块显示关联业务信息 -->
    <div v-if="crossModuleInfo.show" class="cross-module-panel">
      <h4>{{ crossModuleInfo.title }}</h4>
      <ul class="cross-module-list">
        <li v-for="item in crossModuleInfo.items" :key="item.key" class="cross-module-item">
          <span class="cm-label">{{ item.label }}：</span>
          <span :class="{ 'cm-warn': item.warning }">{{ item.value }}</span>
        </li>
      </ul>
    </div>

    <!-- 传习活动：批量学员签到与出席列表 -->
    <AttendancePanel
      v-if="meta.key === 'teaching_activity' && attendanceActivity"
      :key="String(attendanceActivity.id)"
      :activity-id="Number(attendanceActivity.id)"
      :activity-theme="String(attendanceActivity['活动主题'] ?? '')"
      :teacher="String(attendanceActivity['主讲传承人'] ?? '')"
    />

    <!-- 青年培养：签到课次核实与转班确认 -->
    <AttendanceLedgerPanel
      v-if="meta.key === 'young_talent'"
      @changed="reload"
    />

    <table class="data-table">
      <thead>
        <tr>
          <th v-for="column in meta.fields" :key="column">{{ column }}</th>
          <th>当前状态</th>
          <th>可执行动作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="String(row.id)" :data-testid="`row-${row.id}`" :data-status="String(row.status)">
          <td v-for="column in meta.fields" :key="column">{{ row[column] ?? '—' }}</td>
          <td>{{ row.status }}</td>
          <td class="row-actions">
            <button
              v-for="action in meta.actions"
              :key="action"
              class="link"
              type="button"
              :data-testid="`action-${row.id}-${action}`"
              @click="runAction(action, row)"
            >
              {{ action }}
            </button>
            <button
              v-if="meta.key === 'teaching_activity'"
              class="link"
              type="button"
              :data-testid="`attendance-manage-${row.id}`"
              @click="openAttendance(row)"
            >
              签到管理
            </button>
          </td>
        </tr>
        <tr v-if="!rows.length">
          <td :colspan="meta.fields.length + 2" class="empty-state">
            暂无{{ meta.name }}数据，可先登记{{ meta.entity }}
          </td>
        </tr>
      </tbody>
    </table>

    <div v-if="showCreate" class="modal-backdrop" data-testid="create-modal">
      <form class="modal" @submit.prevent="submitCreate">
        <h3>登记{{ meta.entity }}</h3>
        <label v-for="field in meta.fields" :key="field" class="create-field">
          <span>{{ field }}</span>
          <input v-model="createValues[field]" :data-testid="`create-${field}`" required />
        </label>
        <div class="page-actions">
          <button class="btn" type="button" @click="showCreate = false">取消</button>
          <button class="btn primary" data-testid="submit-create" type="submit" :disabled="creating">
            {{ creating ? '提交中…' : '确认登记' }}
          </button>
        </div>
      </form>
    </div>

    <footer class="page-foot">
      <span>共 {{ total }} 条{{ meta.name }}记录</span>
      <span v-if="errorMessage" class="error-text">{{ errorMessage }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import {
  createEntry,
  downloadEntries,
  listEntries,
  moduleMeta,
  runAction as applyAction,
} from '@/api/backend-service'
import AttendancePanel from './AttendancePanel.vue'
import AttendanceLedgerPanel from './AttendanceLedgerPanel.vue'
import type { EntryRow } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = moduleMeta(props.moduleKey)
const rows = ref<EntryRow[]>([])
const total = ref(0)
const errorMessage = ref('')
const filters = ref<Record<string, string>>({})
const filterFields = meta.fields.slice(0, 3)
const showCreate = ref(false)
const creating = ref(false)
const createValues = ref<Record<string, string>>({})
const attendanceActivity = ref<EntryRow | null>(null)

function openAttendance(row: EntryRow) {
  attendanceActivity.value = row
}
const stats = computed(() => [
  { label: meta.metrics[0], value: total.value },
  { label: meta.metrics[1], value: rows.value.filter((row) => row.status === meta.statuses[1]).length },
  {
    label: meta.metrics[2],
    value: rows.value.filter((row) => row.status === meta.statuses[meta.statuses.length - 1]).length,
  },
])
const statusSummary = computed(() =>
  meta.statuses.map((status) => ({
    status,
    count: rows.value.filter((row) => String(row.status) === status).length,
  })),
)

// 跨模块联动数据
const crossInheritorRows = ref<EntryRow[]>([])
const crossMediaRows = ref<EntryRow[]>([])

const crossModuleInfo = computed(() => {
  // 评估模块：显示关联传承人审批状态
  if (props.moduleKey === 'evaluation') {
    const inheritors = crossInheritorRows.value
    const items = inheritors.length > 0
      ? inheritors.map((r: EntryRow) => ({
          key: String(r.id),
          label: `${r['姓名'] || '—'}（${r['传承项目'] || '—'}）`,
          value: `${r.status || '—'} | ${r['传承状态'] || '—'}`,
          warning: String(r.status || '').includes('待审核') || String(r.status || '').includes('草稿'),
        }))
      : [{ key: 'none', label: '关联传承人', value: '暂无数据', warning: false }]
    return { show: true, title: '关联传承人审批状态', items }
  }

  // 展演模块：显示关联媒体报道统计
  if (props.moduleKey === 'exhibition') {
    const media = crossMediaRows.value
    const total = media.length
    const published = media.filter((r: EntryRow) => String(r.status) === '已收录').length
    const pending = media.filter((r: EntryRow) => String(r.status) === '待审核').length
    return {
      show: true,
      title: '关联媒体报道统计',
      items: [
        { key: 'total', label: '报道总数', value: String(total), warning: false },
        { key: 'published', label: '已收录', value: String(published), warning: false },
        { key: 'pending', label: '待审核', value: String(pending), warning: pending > 0 },
      ],
    }
  }

  return { show: false, title: '', items: [] }
})

// 监听模块切换，加载跨模块数据
watch(
  () => props.moduleKey,
  async (newKey: string) => {
    crossInheritorRows.value = []
    crossMediaRows.value = []
    attendanceActivity.value = null
    if (newKey === 'evaluation') {
      try {
        const result = await listEntries('inheritor', {})
        crossInheritorRows.value = result.items
      } catch { /* 静默失败 */ }
    } else if (newKey === 'exhibition') {
      try {
        const result = await listEntries('media_coverage', {})
        crossMediaRows.value = result.items
      } catch { /* 静默失败 */ }
    }
  },
  { immediate: true },
)

function resetFilters() {
  filters.value = {}
  void reload()
}

async function exportRows() {
  errorMessage.value = ''
  try {
    await downloadEntries(meta.key, filters.value)
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '导出失败'
  }
}

function openCreate() {
  createValues.value = Object.fromEntries(meta.fields.map((field) => [field, '']))
  errorMessage.value = ''
  showCreate.value = true
}

async function submitCreate() {
  creating.value = true
  errorMessage.value = ''
  try {
    const result = await createEntry(meta.key, createValues.value)
    if (!result.ok) throw new Error(result.message)
    showCreate.value = false
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '登记失败'
  } finally {
    creating.value = false
  }
}

async function runAction(action: string, row: EntryRow) {
  errorMessage.value = ''
  try {
    const result = await applyAction(meta.key, Number(row.id), action)
    if (!result.ok) throw new Error(result.message)
    await reload()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '操作失败'
  }
}

async function reload() {
  errorMessage.value = ''
  try {
    const payload = await listEntries(meta.key, filters.value)
    rows.value = payload.items
    total.value = payload.total
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '业务列表读取失败'
  }
}

onMounted(reload)
</script>
