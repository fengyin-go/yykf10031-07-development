<template>
  <section class="attendance-panel">
    <header class="panel-head">
      <h4>签到课次核实（青年培养只采信实际有效的出席记录）</h4>
      <button class="btn ghost" type="button" @click="reload">刷新台账</button>
    </header>

    <p v-if="panelError" class="error-text">{{ panelError }}</p>

    <table class="receipt-table">
      <thead>
        <tr>
          <th>学员</th>
          <th>指导教师</th>
          <th>班籍状态</th>
          <th>有效课次</th>
          <th>签到回执核实</th>
          <th>转班办理</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in students" :key="String(row.id)" :data-testid="`ledger-row-${row.id}`">
          <td>{{ row['学员姓名'] }}</td>
          <td>{{ row['指导教师'] }}</td>
          <td :class="{ 'cm-warn': (row['班籍状态'] || '在班') !== '在班' }">
            {{ row['班籍状态'] || '在班' }}
          </td>
          <td data-testid="lesson-count">{{ row['有效课次'] ?? 0 }}</td>
          <td>
            <button class="link" type="button" @click="openLedger(row)">核实签到回执</button>
          </td>
          <td>
            <button
              v-if="(row['班籍状态'] || '在班') !== '在班'"
              class="link"
              type="button"
              :data-testid="`confirm-transfer-${row.id}`"
              @click="confirmTransfer(row)"
            >
              确认转班
            </button>
            <span v-else>—</span>
          </td>
        </tr>
      </tbody>
    </table>

    <div v-if="ledgerStudent" class="modal-backdrop" data-testid="ledger-modal">
      <div class="modal attendance-modal">
        <h3>{{ ledgerStudent['学员姓名'] }} 的签到回执台账</h3>
        <p class="modal-tip">
          有效课次：<strong data-testid="ledger-lesson-count">{{ ledger?.['有效课次'] ?? 0 }}</strong>
          ，覆盖 {{ ledger?.credited_activity_count ?? 0 }} 场活动；未出席和资格不符的签到不计课次。
        </p>
        <table v-if="ledger && ledger.receipts.length" class="receipt-table">
          <thead>
            <tr>
              <th>受理编号</th>
              <th>活动</th>
              <th>出席</th>
              <th>办理结果</th>
              <th>有效课次</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="receipt in ledger.receipts" :key="receipt.receipt_no">
              <td>{{ receipt.sheet_no }}</td>
              <td>{{ receipt.activity_theme }}</td>
              <td>{{ receipt.attended ? '已出席' : '未出席' }}</td>
              <td :class="{ 'cm-warn': receipt.status !== '已入账' }">{{ receipt.status }}</td>
              <td>{{ receipt.lesson_count }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="panel-empty">该学员暂无签到回执，有效课次为 0。</p>
        <div class="page-actions">
          <button class="btn primary" type="button" @click="ledgerStudent = null">关闭</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'

import {
  confirmStudentTransfer,
  listEntries,
  loadStudentAttendance,
  type AttendanceLedger,
} from '@/api/backend-service'
import type { EntryRow } from '@/data/types'

const emit = defineEmits<{ (event: 'changed'): void }>()

const students = ref<EntryRow[]>([])
const ledgerStudent = ref<EntryRow | null>(null)
const ledger = ref<AttendanceLedger | null>(null)
const panelError = ref('')

async function reload() {
  panelError.value = ''
  try {
    const result = await listEntries('young_talent', {})
    students.value = result.items
  } catch (error) {
    panelError.value = error instanceof Error ? error.message : '学员列表读取失败'
  }
}

async function openLedger(row: EntryRow) {
  panelError.value = ''
  try {
    ledgerStudent.value = row
    ledger.value = await loadStudentAttendance(Number(row.id))
  } catch (error) {
    panelError.value = error instanceof Error ? error.message : '签到台账读取失败'
    ledgerStudent.value = null
  }
}

async function confirmTransfer(row: EntryRow) {
  panelError.value = ''
  try {
    const result = await confirmStudentTransfer(Number(row.id))
    panelError.value = result.message
    await reload()
    emit('changed')
  } catch (error) {
    panelError.value = error instanceof Error ? error.message : '转班确认失败'
  }
}

onMounted(reload)
</script>
