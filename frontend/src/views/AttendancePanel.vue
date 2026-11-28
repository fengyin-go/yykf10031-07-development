<template>
  <section class="attendance-panel">
    <header class="panel-head">
      <h4>批量学员签到（按实际签到入账有效课次）</h4>
      <div class="panel-actions">
        <button class="btn primary" data-testid="open-batch-attendance" type="button" @click="openBatch">
          批量签到登记
        </button>
        <button class="btn ghost" type="button" @click="reloadSheets">刷新出席列表</button>
      </div>
    </header>

    <p v-if="panelError" class="error-text">{{ panelError }}</p>

    <div v-if="!sheets.length" class="panel-empty">本活动暂无签到单，可先批量登记学员签到。</div>
    <article v-for="sheet in sheets" :key="sheet.sheet_no" class="sheet-card" :data-testid="`sheet-${sheet.sheet_no}`">
      <div class="sheet-meta">
        <strong>受理编号：{{ sheet.sheet_no }}</strong>
        <span>受理时间：{{ sheet.submitted_at }}</span>
        <span>主讲：{{ sheet.teacher }}</span>
      </div>
      <table class="receipt-table">
        <thead>
          <tr>
            <th>回执编号</th>
            <th>学员</th>
            <th>是否出席</th>
            <th>资格校验</th>
            <th>办理结果</th>
            <th>有效课次</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="receipt in sheet.receipts" :key="receipt.receipt_no" :data-testid="`receipt-${receipt.receipt_no}`">
            <td>{{ receipt.receipt_no }}</td>
            <td>{{ receipt.student_name }}</td>
            <td>{{ receipt.attended ? '已出席' : '未出席' }}</td>
            <td>{{ receipt.eligibility_note || '—' }}</td>
            <td :class="{ 'cm-warn': receipt.status !== '已入账' }">{{ receipt.status }}</td>
            <td>{{ receipt.lesson_count }}</td>
          </tr>
        </tbody>
      </table>
      <div class="sheet-actions">
        <button class="link" type="button" @click="openSupplement(sheet)">在本单补记学员</button>
      </div>
    </article>

    <!-- 批量签到 / 补记弹窗 -->
    <div v-if="showModal" class="modal-backdrop" data-testid="attendance-modal">
      <form class="modal attendance-modal" @submit.prevent="submit">
        <h3>{{ mode === 'supplement' ? `在签到单 ${targetSheetNo} 补记` : `为「${activityTheme}」批量签到` }}</h3>
        <p class="modal-tip">
          逐条勾选实际到课学员；未勾选视为未出席。换班未确认的学员将挂起，待保护单位确认后再在原单补记。
        </p>
        <table class="receipt-table">
          <thead>
            <tr>
              <th>学员</th>
              <th>指导教师</th>
              <th>班籍状态</th>
              <th>实际出席</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="candidate in candidates" :key="candidate.id">
              <td>{{ candidate['学员姓名'] }}</td>
              <td>{{ candidate['指导教师'] }}</td>
              <td :class="{ 'cm-warn': candidate['班籍状态'] !== '在班' }">
                {{ candidate['班籍状态'] || '在班' }}
              </td>
              <td>
                <input
                  v-model="attendedIds"
                  type="checkbox"
                  :value="candidate.id"
                  :data-testid="`attend-${candidate.id}`"
                />
              </td>
            </tr>
          </tbody>
        </table>
        <p v-if="submitMessage" class="modal-result" :class="{ 'error-text': !lastOk }">{{ submitMessage }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="showModal = false">关闭</button>
          <button class="btn primary" data-testid="submit-attendance" type="submit" :disabled="submitting">
            {{ submitting ? '提交中…' : '提交整批签到' }}
          </button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  loadActivityAttendance,
  listEntries,
  submitBatchAttendance,
  supplementAttendance,
  type AttendanceEntry,
  type AttendanceSheet,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const props = defineProps<{
  activityId: number
  activityTheme: string
  teacher: string
}>()

const sheets = ref<AttendanceSheet[]>([])
const candidates = ref<EntryRow[]>([])
const attendedIds = ref<number[]>([])
const showModal = ref(false)
const submitting = ref(false)
const panelError = ref('')
const submitMessage = ref('')
const lastOk = ref(false)
const mode = ref<'batch' | 'supplement'>('batch')
const targetSheetNo = ref('')

async function reloadSheets() {
  panelError.value = ''
  try {
    const result = await loadActivityAttendance(props.activityId)
    sheets.value = result.sheets
  } catch (error) {
    panelError.value = error instanceof Error ? error.message : '出席列表读取失败'
  }
}

async function loadCandidates() {
  const result = await listEntries('young_talent', {})
  candidates.value = result.items.filter(
    (row) => !props.teacher || String(row['指导教师'] ?? '').includes(props.teacher),
  )
}

function openBatch() {
  mode.value = 'batch'
  targetSheetNo.value = ''
  submitMessage.value = ''
  attendedIds.value = []
  void loadCandidates().then(() => {
    showModal.value = true
  })
}

function openSupplement(sheet: AttendanceSheet) {
  mode.value = 'supplement'
  targetSheetNo.value = sheet.sheet_no
  submitMessage.value = ''
  // 补记时默认只勾选尚未入账的学员，避免重录已入账人员
  const creditedNames = new Set(
    sheet.receipts.filter((r) => r.lesson_count > 0).map((r) => r.student_name),
  )
  void loadCandidates().then(() => {
    attendedIds.value = candidates.value
      .filter((row) => !creditedNames.has(String(row['学员姓名'])))
      .map((row) => Number(row.id))
    showModal.value = true
  })
}

async function submit() {
  submitting.value = true
  panelError.value = ''
  const entries: AttendanceEntry[] = candidates.value.map((row) => ({
    student_id: Number(row.id),
    student_name: String(row['学员姓名']),
    attended: attendedIds.value.includes(Number(row.id)),
  }))
  try {
    const result =
      mode.value === 'supplement'
        ? await supplementAttendance(targetSheetNo.value, entries)
        : await submitBatchAttendance(props.activityId, entries)
    lastOk.value = result.ok
    submitMessage.value = result.duplicated
      ? `${result.message}（受理编号：${result.sheet.sheet_no}）`
      : result.message
    await reloadSheets()
  } catch (error) {
    lastOk.value = false
    submitMessage.value = error instanceof Error ? error.message : '签到提交失败'
  } finally {
    submitting.value = false
  }
}

onMounted(reloadSheets)
</script>
