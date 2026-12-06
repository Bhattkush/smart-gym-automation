export type User = { id: number; name: string; email: string; gym: string; demo: boolean; timezone: string }
export type Item = { id: number; [field: string]: any }
export type Cycle = { id: number; plan: string; plan_id: number; expiry: string; start: string; due_on: string; fee: string; balance: string; state: string; payment_status: string }
export type Member = { id: number; name: string; code: string; phone: string; email: string | null; status: string; joined: string; membership: Cycle | null }
export type Action = { kind: string; name: string; date?: string; amount?: string; member_id: number }
export type Dashboard = {
  today: string; gym: string; members: number; active: number; expired: number; registrations: number; birthdays: number; expiring_soon: number
  visits_today: number; present: number; collections_today: string; collections_month: string; pending: string; overdue: number
  revenue: { month: string; amount: string }[]; recent: Member[]; upcoming: Member[]
  distribution: { name: string; value: number }[]; week: { day: string; visits: number }[]
  actions: Action[]; action_counts: Record<string, number>; automation_active: boolean; demo: boolean
}

export let token = sessionStorage.getItem('ff-token') || ''
export function setToken(value: string) {
  token = value
  if (value) sessionStorage.setItem('ff-token', value)
  else sessionStorage.removeItem('ff-token')
}

async function request(path: string, init: RequestInit = {}) {
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', 'Bearer ' + token)
  if (typeof init.body === 'string') headers.set('Content-Type', 'application/json')
  const response = await fetch('/api' + path, { ...init, headers })
  if (response.ok) return response
  if (response.status === 401 && path !== '/auth/login') {
    setToken('')
    window.dispatchEvent(new Event('gym:signout'))
  }
  const error = await response.json().catch(() => ({}))
  const detail = Array.isArray(error.detail) ? error.detail.map((item: {loc: string[]; msg: string}) =>
    item.loc.slice(1).join(' ') + ' ' + item.msg).join(' · ') : error.detail
  throw new Error(detail || 'The request could not be completed.')
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  return (await request(path, init)).json()
}

export async function mutate<T>(path: string, method: string, values?: unknown): Promise<T> {
  return api<T>(path, { method, body: values === undefined ? undefined : JSON.stringify(values) })
}

export async function file(path: string, name?: string) {
  const response = await request(path)
  const href = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = href
  anchor.download = name || response.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1] || 'download'
  anchor.click()
  window.setTimeout(() => URL.revokeObjectURL(href), 1000)
}

export const money = (value: number | string = 0) => new Intl.NumberFormat('en-IN', {
  style: 'currency', currency: 'INR', maximumFractionDigits: 2,
  minimumFractionDigits: Number(value) % 1 === 0 ? 0 : 2,
}).format(Number(value))
export const day = (value?: string | null) => value ? new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }).format(new Date(value.includes('T') ? value : value + 'T00:00:00')) : '—'
export const stamp = (value?: string | null) => value ? new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' }).format(new Date(value)) : '—'
export const pretty = (value: string) => value.replaceAll('_', ' ').replace(/^./, c => c.toUpperCase())
