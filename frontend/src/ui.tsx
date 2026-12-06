import { useEffect, useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { AlertCircle, Check, LoaderCircle, X } from 'lucide-react'
import { api, pretty } from './api'

export function useData<T>(path: string, revision = 0) {
  const [data, setData] = useState<T>()
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    setData(undefined)
    setError('')
    api<T>(path, { signal: controller.signal }).then(setData).catch(error => {
      if (!controller.signal.aborted) setError(error.message)
    })
    return () => controller.abort()
  }, [path, revision])
  return { data, error }
}

export function Load({ error, children }: { error?: string; children?: ReactNode }) {
  if (error) return <div className="state error"><AlertCircle size={20}/>{error}</div>
  return children ?? <div className="state" role="status"><LoaderCircle className="spin" size={20}/> Loading workspace…</div>
}

export function Empty({ children = 'No records yet.' }: { children?: ReactNode }) {
  return <div className="state">{children}</div>
}

export function Badge({ state }: { state: string }) {
  return <span className={'badge badge-' + state}><i/>{pretty(state)}</span>
}

export function Avatar({ name, index = 0 }: { name: string; index?: number }) {
  return <span className={'avatar avatar-' + index % 6}>{name.trim().split(/\s+/).slice(0, 2).map(part => part[0]).join('').toUpperCase()}</span>
}

export function Heading({ title, description, children }: { title: string; description: string; children?: ReactNode }) {
  return <div className="page-heading"><div><h1>{title}</h1><p>{description}</p></div><div className="heading-actions">{children}</div></div>
}

export function Table({ headings, children }: { headings: string[]; children: ReactNode }) {
  return <div className="table-scroll"><table><thead><tr>{headings.map((title, index) => <th key={index}>{title}</th>)}</tr></thead><tbody>{children}</tbody></table></div>
}

export type Field = {
  name: string; label: string; type?: string; required?: boolean; placeholder?: string
  options?: { label: string; value: string | number }[]; min?: number; max?: number; step?: number; wide?: boolean
}
export type ViewModal = { title: string; subtitle?: string; content?: ReactNode; fields?: Field[]; defaults?: Record<string, any>; submit?: string; save?: (values: Record<string, any>) => Promise<unknown>; danger?: boolean }
export type OpenModal = (modal: ViewModal) => void

export function Modal({ spec, close, done }: { spec: ViewModal; close: () => void; done: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [values, setValues] = useState<Record<string, any>>(spec.defaults || {})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { dialog.current?.showModal() }, [])
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!spec.save || busy) return
    setBusy(true)
    setError('')
    try { await spec.save(values); done() }
    catch (error) { setError((error as Error).message); setBusy(false) }
  }
  return <dialog ref={dialog} className="dialog" onCancel={event => { event.preventDefault(); if (!busy) close() }} onClick={event => { if (event.target === dialog.current && !busy) close() }}>
    <div className="dialog-inner"><header><div><h2>{spec.title}</h2>{spec.subtitle && <p>{spec.subtitle}</p>}</div><button className="icon-button" type="button" aria-label="Close dialog" onClick={close} disabled={busy}><X size={19}/></button></header>
    <form onSubmit={submit}>
      {spec.content}
      {!!spec.fields?.length && <div className="form-grid">{spec.fields.map(field => {
        const change = (value: unknown) => setValues(previous => ({ ...previous, [field.name]: value }))
        return <label key={field.name} className={field.wide || field.type === 'textarea' ? 'span-two' : ''}>
          {field.type !== 'checkbox' && <span>{field.label}</span>}
          {field.options ? <select value={values[field.name] ?? ''} onChange={event => change(event.target.value)} required={field.required}>
            <option value="">Select {field.label.toLowerCase()}</option>{field.options.map(option => <option key={option.value} value={option.value}>{option.label}</option>)}
          </select> : field.type === 'textarea' ? <textarea value={values[field.name] ?? ''} onChange={event => change(event.target.value)} required={field.required} placeholder={field.placeholder} rows={4}/>
            : field.type === 'checkbox' ? <span className="check-label"><input type="checkbox" checked={!!values[field.name]} onChange={event => change(event.target.checked)}/>{field.label}</span>
            : <input type={field.type || 'text'} value={values[field.name] ?? ''} onChange={event => change(event.target.value)} required={field.required} placeholder={field.placeholder} min={field.min} max={field.max} step={field.step}/>}
        </label>
      })}</div>}
      {error && <p className="error" role="alert">{error}</p>}
      {spec.save && <footer><button className="button secondary" type="button" onClick={close} disabled={busy}>Cancel</button><button className={'button ' + (spec.danger ? 'danger' : 'primary')} disabled={busy}>{busy && <LoaderCircle className="spin" size={15}/>} {spec.submit || 'Save changes'}</button></footer>}
    </form></div>
  </dialog>
}

export function Toast({ message, dismiss }: { message: string; dismiss: () => void }) {
  useEffect(() => { const timer = window.setTimeout(dismiss, 4000); return () => clearTimeout(timer) }, [message, dismiss])
  return <div className="toast" role="status"><Check size={17}/>{message}<button className="icon-button" onClick={dismiss} aria-label="Dismiss"><X size={15}/></button></div>
}
