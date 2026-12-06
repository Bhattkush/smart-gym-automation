import { useEffect, useState } from 'react'
import { ArrowRight, Download, Plus, Search } from 'lucide-react'
import { day, file, money, mutate, pretty, stamp } from './api'
import type { Item, User } from './api'
import { amount, input, options, paymentForm, select, text } from './actions'
import { Avatar, Badge, Empty, Heading, Load, Table, useData } from './ui'
import type { Field, OpenModal } from './ui'

export type ModuleProps = { user:User; revision:number; open:OpenModal; launch:(action:()=>Promise<unknown>)=>void; member:(id:number)=>void; add:()=>void; query:string; go:(page:string)=>void }

export function Members(props:ModuleProps) {
  const [query,setQuery] = useState(props.query)
  const [status,setStatus] = useState('')
  const [page,setPage] = useState(0)
  useEffect(() => { setQuery(props.query); setPage(0) },[props.query])
  const {data:rows,error} = useData<Item[]>('/members?limit=50&offset='+page*50+'&q='+encodeURIComponent(query)+(status?'&status='+status:''),props.revision)
  return <><Heading title="Members" description="Manage member profiles and membership history."><button className="button secondary" onClick={()=>props.launch(()=>file('/reports/members?format=csv'))}><Download size={16}/> Export members</button><button className="button primary" onClick={props.add}><Plus size={17}/> Add member</button></Heading>
    <div className="card"><div className="toolbar"><label className="input-search"><Search size={17}/><input aria-label="Search members" placeholder="Search name, number or member ID" value={query} onChange={event => {setQuery(event.target.value);setPage(0)}}/></label><select aria-label="Membership status" value={status} onChange={event=>{setStatus(event.target.value);setPage(0)}}><option value="">All statuses</option>{options(['active','expired','inactive','suspended','frozen','cancelled','upcoming','archived']).map(o=><option value={o.value} key={o.value}>{o.label}</option>)}</select></div>
      <Load error={error}>{rows && (rows.length ? <Table headings={['Member','Mobile','Membership','Status','Expiry','']}>{rows.map((row,index)=><tr key={row.id}><td><button className="member-cell" onClick={()=>props.member(row.id)}><Avatar name={row.name} index={index}/><span><b>{row.name}</b><small>{row.code}</small></span></button></td><td>{row.phone}</td><td>{row.membership?.plan || '—'}</td><td><Badge state={row.status}/></td><td>{day(row.membership?.expiry)}</td><td><button className="icon-button" onClick={()=>props.member(row.id)} aria-label={'Open '+row.name}><ArrowRight size={16}/></button></td></tr>)}</Table> : <Empty>No members match your search.</Empty>)}</Load>
      <div className="table-footer"><button className="button small secondary" disabled={page===0} onClick={()=>setPage(page-1)}>Previous</button><span>Page {page+1}</span><button className="button small secondary" disabled={rows?.length!==50} onClick={()=>setPage(page+1)}>Next</button></div>
    </div></>
}

export function Payments(props:ModuleProps) {
  const [tab,setTab] = useState('history')
  const path = tab === 'balances' ? '/balances' : '/payments'
  const {data,error} = useData<Item[]>(path,props.revision)
  return <><Heading title="Payments" description="Track collections, outstanding fees and refunds."><button className="button primary" onClick={()=>props.launch(()=>paymentForm(props.open))}><Plus size={17}/> Record payment</button></Heading>
    <div className="tabs"><button className={tab==='history'?'selected':''} onClick={()=>setTab('history')}>Payment history</button><button className={tab==='balances'?'selected':''} onClick={()=>setTab('balances')}>Outstanding balances</button></div>
    <div className="card"><Load error={error}>{data && (data.length ? tab==='balances' ?
      <Table headings={['Member','Plan','Due date','Balance','Status','']}>{data.map(row=><tr key={row.id}><td>{row.member}</td><td>{row.plan}</td><td>{day(row.due_on)}</td><td>{money(row.balance)}</td><td><Badge state={row.payment_status}/></td><td><button className="button small secondary" onClick={()=>props.launch(()=>paymentForm(props.open,row.id))}>Record payment</button></td></tr>)}</Table> :
      <Table headings={['Member','Plan','Date','Amount','Method','Receipt','']}>{data.map(row=><tr key={row.id}><td>{row.member}</td><td>{row.plan}</td><td>{day(row.paid_on)}</td><td>{money(row.amount)}</td><td>{pretty(row.mode)}</td><td><button className="text-button" onClick={()=>props.launch(()=>file('/payments/'+row.id+'/receipt'))}><Download size={15}/> PDF</button></td><td>{Number(row.amount)>0 && <button className="button small secondary" onClick={()=>props.open({title:'Record refund',subtitle:row.member+' · '+money(row.amount),fields:[amount('amount','Refund amount'),text('reference','Refund reference',true)],defaults:{reference:'REF-'+crypto.randomUUID()},submit:'Record refund',save:values=>mutate('/payments/'+row.id+'/refund','POST',values)})}>Refund</button>}</td></tr>)}</Table> : <Empty/>)}</Load></div></>
}

export function Attendance(props:ModuleProps) {
  const [filter,setFilter] = useState('all')
  const [period,setPeriod] = useState('')
  const [query,setQuery] = useState('')
  const params = new URLSearchParams()
  if (query) params.set('q',query)
  if (filter==='present') params.set('present','true')
  if (filter==='day' && period.length===10) {
    params.set('from_date',period)
    params.set('to_date',period)
  }
  if (filter==='month' && period.length===7) {
    const [year,month]=period.split('-').map(Number)
    params.set('from_date',period+'-01')
    params.set('to_date',period+'-'+new Date(year,month,0).getDate())
  }
  const {data,error} = useData<Item[]>('/attendance?'+params,props.revision)
  const manual = (code = '', action = 'entry') => props.open({
    title:'Mark attendance',fields:[text('code','Member ID',true),select('action','Visit action',options(['entry','exit']),true)],
    defaults:{code,action},submit:'Save attendance',save:values=>mutate('/attendance','POST',{...values,method:'member_id'}),
  })
  const manualMember = () => props.open({title:'Mark attendance',subtitle:'Search a member name or member ID.',content:<AttendancePicker start={(code)=>manual(code)}/>})
  return <><Heading title="Attendance" description="Find members and track daily or monthly visits."><button className="button secondary" onClick={()=>manual()}>Enter member ID</button><button className="button primary" onClick={manualMember}><Plus size={17}/> Mark attendance</button></Heading>
  <div className="card"><div className="toolbar"><label className="input-search"><Search size={17}/><input aria-label="Search attendance" placeholder="Search visits by member" value={query} onChange={event=>setQuery(event.target.value)}/></label><select value={filter} aria-label="Attendance status" onChange={event=>{setFilter(event.target.value);setPeriod('')}}><option value="all">All visits</option><option value="present">Currently present</option><option value="day">By date</option><option value="month">By month</option></select>{['day','month'].includes(filter) && <input aria-label="Attendance date" type={filter==='day'?'date':'month'} value={period} onChange={event=>setPeriod(event.target.value)}/>}</div>
    <Load error={error}>{data && (data.length ? <Table headings={['Member','Member ID','Membership','Entry','Exit','']}>{data.map(row=><tr key={row.id}><td>{row.member}</td><td>{row.code}</td><td><Badge state={row.membership_status}/></td><td>{stamp(row.entered_at)}</td><td>{row.exited_at ? stamp(row.exited_at) : <Badge state="present"/>}</td><td>{!row.exited_at&&<button className="button small secondary" onClick={()=>manual(row.code,'exit')}>Check out</button>}</td></tr>)}</Table> : <Empty>No visits match these filters.</Empty>)}</Load></div></>
}

function AttendancePicker({start}:{start:(code:string)=>void}) {
  const [query,setQuery]=useState('')
  const {data,error}=useData<Item[]>('/members?limit=15&q='+encodeURIComponent(query))
  return <><label className="input-search"><Search size={17}/><input aria-label="Find member" placeholder="Name or member ID" value={query} onChange={event=>setQuery(event.target.value)}/></label>
    <Load error={error}>{data && (data.length?<div className="stack-list">{data.map(row=><div key={row.id}><div><b>{row.name}</b><small>{row.code} · {pretty(row.status)}</small></div><button type="button" className="button secondary small" onClick={()=>start(row.code)}>Select</button></div>)}</div>:<Empty>No members match this search.</Empty>)}</Load></>
}

type CrudConfig = {title:string; description:string; label:string; path:string; fields:Field[]; columns:{label:string; key:string; format?:(value:any)=>string}[]; normalize?:(values:Record<string,any>)=>unknown; readonly?:boolean; defaults?:Record<string,any>}
export function Crud({config, ...props}:ModuleProps & {config:CrudConfig}) {
  const {data,error}=useData<Item[]>(config.path,props.revision)
  const edit=(row?:Item)=>props.open({title:(row?'Edit ':'Add ')+config.label,fields:config.fields,defaults:row||config.defaults,
    save:values=>{const selected=Object.fromEntries(config.fields.map(field=>[field.name,values[field.name]]));return mutate(config.path+(row?'/'+row.id:''),row?'PUT':'POST',config.normalize?config.normalize(selected):selected)}})
  return <><Heading title={config.title} description={config.description}>{!config.readonly && <button className="button primary" onClick={()=>edit()}><Plus size={17}/> Add {config.label}</button>}</Heading>
    <div className="card"><Load error={error}>{data && (data.length?<Table headings={[...config.columns.map(c=>c.label),...(!config.readonly?['']:[])]}>{data.map(row=><tr key={row.id}>{config.columns.map(c=><td key={c.key}>{c.format?c.format(row[c.key]):row[c.key]??'—'}</td>)}{!config.readonly&&<td><button className="button small secondary" onClick={()=>edit(row)}>Edit</button></td>}</tr>)}</Table>:<Empty/>)}</Load></div></>
}

export function Plans(props:ModuleProps) {
  return <Crud {...props} config={{title:'Membership plans',description:'Set durations and pricing for the memberships you offer.',label:'plan',path:'/plans',
    fields:[text('name','Plan name',true),{...input('days','Duration (days)','number',true),min:1,max:3652059},amount('price','Fee'),input('active','Plan is available','checkbox')],
    columns:[{label:'Plan',key:'name'},{label:'Duration',key:'days',format:value=>value+' days'},{label:'Fee',key:'price',format:money},{label:'Status',key:'active',format:value=>value?'Available':'Archived'}],
    normalize:values=>({...values,days:Number(values.days),active:!!values.active}),defaults:{active:true}}}/>
}
