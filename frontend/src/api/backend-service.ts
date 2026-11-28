import { request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult } from '@/data/types'

export { moduleMeta }

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}?${query}`)
  if (!response.ok) throw new Error('业务数据读取失败')
  return await response.json()
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new Error('业务数据导出失败')
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new Error('运营概览读取失败')
  return await response.json()
}

// ── 批量学员签到 ────────────────────────────────────────────────

export type AttendanceEntry = {
  student_id?: number
  student_name: string
  attended: boolean
}

export type AttendanceReceipt = {
  receipt_no: string
  student_id: number | null
  student_name: string
  attended: boolean
  eligible: boolean
  eligibility_note: string
  status: string
  lesson_count: number
  message: string
  recorded_at: string
}

export type AttendanceSheet = {
  sheet_no: string
  activity_id: number
  activity_theme: string
  teacher: string
  client_token: string
  submitted_at: string
  receipts: AttendanceReceipt[]
}

export type AttendanceSubmitResult = {
  ok: boolean
  duplicated: boolean
  message: string
  sheet: AttendanceSheet
}

export type AttendanceListResult = {
  activity_id: number
  sheets: AttendanceSheet[]
  total: number
}

export type AttendanceLedger = {
  ok: boolean
  student_id: number
  student_name: string
  有效课次: number
  credited_activity_count: number
  receipts: (AttendanceReceipt & {
    sheet_no: string
    activity_id: number
    activity_theme: string
  })[]
}

export async function submitBatchAttendance(
  activityId: number,
  entries: AttendanceEntry[],
  clientToken?: string,
): Promise<AttendanceSubmitResult> {
  const response = await request(`/api/teaching_activity/${activityId}/attendance`, {
    method: 'POST',
    body: JSON.stringify({ entries, client_token: clientToken ?? null }),
  })
  if (!response.ok) throw new Error((await response.json()).detail ?? '签到单提交失败')
  return await response.json()
}

export async function loadActivityAttendance(
  activityId: number,
): Promise<AttendanceListResult> {
  const response = await request(`/api/teaching_activity/${activityId}/attendance`)
  if (!response.ok) throw new Error('学员出席列表读取失败')
  return await response.json()
}

export async function supplementAttendance(
  sheetNo: string,
  entries: AttendanceEntry[],
): Promise<AttendanceSubmitResult> {
  const response = await request(`/api/attendance/${sheetNo}/supplement`, {
    method: 'POST',
    body: JSON.stringify({ entries }),
  })
  if (!response.ok) throw new Error((await response.json()).detail ?? '签到补记失败')
  return await response.json()
}

export async function loadStudentAttendance(
  studentId: number,
): Promise<AttendanceLedger> {
  const response = await request(`/api/young_talent/${studentId}/attendance`)
  if (!response.ok) throw new Error('学员签到台账读取失败')
  return await response.json()
}

export async function confirmStudentTransfer(
  studentId: number,
  targetTeacher?: string,
): Promise<{ ok: boolean; message: string }> {
  const response = await request(`/api/young_talent/${studentId}/confirm-transfer`, {
    method: 'POST',
    body: JSON.stringify({ target_teacher: targetTeacher ?? null }),
  })
  if (!response.ok) throw new Error((await response.json()).detail ?? '转班确认失败')
  return await response.json()
}
