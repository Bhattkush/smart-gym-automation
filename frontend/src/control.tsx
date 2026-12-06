import { useState } from 'react'
import { ArrowUpRight, ChevronLeft, ChevronRight, Download, FileText, Mail, MessageCircle, Plus, Send, Settings2, Smartphone, Zap } from 'lucide-react'
import { api, file, mutate, pretty, setToken, stamp } from './api'
import type { Item } from './api'
import { input, nullable, options, select, text } from './actions'
import { Badge, Empty, Heading, Load, Table, useData } from './ui'
import type { ModuleProps } from './modules'

type Automation = { settings: Item; rules: Item[]; templates: Item[]; demo: boolean }
const channelInfo = { whatsapp: { icon:MessageCircle,name:'WhatsApp' }, sms: { icon:Smartphone,name:'SMS' }, email:{icon:Mail,name:'Email'} }
const events = ['expiry','expiry_5','expiry_3','expiry_1','expiry_today','renewal_due','final_due','due','welcome','renewal','payment','birthday','announcement']
const eventNames:Record<string,string>={expiry:'Membership expiry',expiry_5:'First expiry reminder',expiry_3:'Second expiry reminder',expiry_1:'Final expiry reminder',expiry_today:'Expires today',renewal_due:'Pending renewal',final_due:'Final payment reminder',due:'Fee due',welcome:'Welcome',renewal:'Renewal confirmation',payment:'Payment confirmation',birthday:'Birthday wish',announcement:'Announcement'}
const eventOptions = events.map(value=>({value,label:eventNames[value]}))
const boolSettings = {active:'Automation enabled',sms_fallback:'Use SMS if WhatsApp fails',birthdays:'Birthday wishes',payment_messages:'Payment confirmations',welcome_messages:'Welcome messages',renewal_messages:'Renewal messages',expiry_messages:'Membership expiry reminders'}

export function AutomationCenter(props:ModuleProps & {initialTab?:string}) {
  const {data,error} = useData<Automation>('/automation',props.revision)
  const [tab,setTab] = useState(props.initialTab || 'schedules')
  const [channel,setChannel] = useState('whatsapp')
  if (!data) return <Load error={error}/>
  const config=data.settings
  const sendTime=String(config.send_hour).padStart(2,'0')+':'+String(config.send_minute).padStart(2,'0')
  const editSettings=()=>props.open({
    title:'Automation settings',fields:[...Object.entries(boolSettings).map(([key,label])=>input(key,label,'checkbox')),
      ...Object.entries(channelInfo).map(([key,info])=>input('use_'+key,info.name+' enabled','checkbox')),
      {...input('retries','Automatic retries','number',true),min:0,max:8},input('send_time','Local send time','time',true)],
    defaults:{...config,send_time:sendTime,...Object.fromEntries(Object.keys(channelInfo).map(key=>['use_'+key,config.channels.includes(key)]))},
    save:values=>mutate('/automation/settings','PUT',{...Object.fromEntries(Object.keys(boolSettings).map(key=>[key,!!values[key]])),
      channels:Object.keys(channelInfo).filter(key=>values['use_'+key]),retries:Number(values.retries),send_hour:Number(values.send_time.split(':')[0]),send_minute:Number(values.send_time.split(':')[1])}),
  })
  const toggle=()=>props.open({title:config.active?'Pause automation?':'Resume automation?',subtitle:'This controls scheduled reminders for this gym.',
    submit:config.active?'Pause automation':'Resume automation',save:()=>mutate('/automation/settings','PUT',{
      ...Object.fromEntries(Object.keys(boolSettings).map(key=>[key,config[key]])),active:!config.active,channels:config.channels,retries:config.retries,send_hour:config.send_hour,send_minute:config.send_minute,
    })})
  const rule=(row?:Item)=>props.open({title:row?'Edit reminder':'Add reminder',
    fields:[text('label','Reminder name',true),{...input('offset','Days relative to expiry or fee due date','number',true),min:-90,max:90,wide:true},select('event','Message template',eventOptions.filter(option=>events.indexOf(option.value)<8),true),input('enabled','Rule enabled','checkbox')],
    defaults:row||{enabled:true,offset:0,event:'expiry'},save:values=>mutate('/automation/rules'+(row?'/'+row.id:''),row?'PUT':'POST',{label:values.label,offset:Number(values.offset),enabled:!!values.enabled,event:values.event})})
  const template=(row:Item)=>props.open({title:'Edit '+(eventNames[row.event] || pretty(row.event))+' template',subtitle:'Available variables include {{member_name}}, {{gym_name}}, {{expiry_date}}, {{due_date}}, {{plan_name}}, {{amount}}, {{payment_amount}}, {{renewal_fee}} and {{days_until_expiry}}.',
    fields:[input('body','Message','textarea',true),...(row.channel!=='email'?[text('provider_template',row.channel==='whatsapp'?'Approved template name':'MSG91 flow ID'),text('language','Language code'),{...text('variables','Provider variables, comma-separated'),wide:true}]:[])],
    defaults:{...row,variables:row.variables.join(', ')},save:values=>mutate('/automation/templates/'+row.event+'/'+row.channel,'PUT',{body:values.body,
      provider_template:nullable(values.provider_template),language:values.language||'en',variables:values.variables.split(',').map((key:string)=>key.trim()).filter(Boolean)})})
  return <><Heading title="Automation center" description="Configure automatic reminders and monitor message delivery."><button className="button secondary" onClick={editSettings}><Settings2 size={17}/> Settings</button><button className="button primary" onClick={()=>setTab('test')}><Send size={16}/> Send test message</button></Heading>
    <section className="automation-hero"><div className="hero-orbit orbit-one"/><div className="hero-orbit orbit-two"/><div className="hero-content"><div className="hero-title"><span className="hero-icon"><Zap size={19} fill="currentColor"/></span><h2>{config.active?'Automation active':'Automation paused'}</h2></div><p>{data.demo?'Demo mode simulates all provider deliveries.' : 'Notifications are processed by the background worker.'} Daily reminders start at {sendTime}.</p></div>
    <button className="hero-link" onClick={toggle}>{config.active?'Pause automation':'Resume automation'} <ArrowUpRight size={16}/></button></section>
    <div className="tabs">{[['schedules','Reminder schedules'],['templates','Message templates'],['history','Notification history'],['test','Preview & test']].map(([key,label])=><button key={key} className={tab===key?'selected':''} onClick={()=>setTab(key)}>{label}</button>)}</div>
    {tab==='schedules'&&<div className="card"><div className="card-heading padded"><div><h2>Reminder rules</h2><p>Negative offsets send before the relevant date. Zero sends on the date.</p></div><button className="button primary" onClick={()=>rule()}><Plus size={16}/> Add rule</button></div>
      {data.rules.length?<Table headings={['Rule','Timing','Template','Status','']}>{data.rules.map(row=><tr key={row.id}><td>{row.label}</td><td>{row.offset===0?'Same day':Math.abs(row.offset)+' day'+(Math.abs(row.offset)>1?'s':'')+(row.offset<0?' before':' after')}</td><td>{eventNames[row.event]}</td><td><Badge state={row.enabled?'active':'paused'}/></td><td className="row-buttons"><button className="button small secondary" onClick={()=>rule(row)}>Edit</button><button className="button small secondary" onClick={()=>props.open({title:'Delete reminder rule?',subtitle:row.label,submit:'Delete rule',danger:true,save:()=>mutate('/automation/rules/'+row.id,'DELETE')})}>Delete</button></td></tr>)}</Table>:<Empty/>}</div>}
    {tab==='templates'&&<><div className="channel-tabs">{Object.entries(channelInfo).map(([key,{icon:Icon,name}])=><button className={'button '+(channel===key?'primary':'secondary')} key={key} onClick={()=>setChannel(key)}><Icon size={16}/>{name}</button>)}</div>
      <div className="tile-grid">{data.templates.filter(row=>row.channel===channel).map(row=><article className="card padded" key={row.id}><h2>{eventNames[row.event] || pretty(row.event)}</h2><p className="template-body">{row.body}</p><button className="button small secondary" onClick={()=>template(row)}>Edit template</button></article>)}</div></>}
    {tab==='history'&&<Notifications {...props} embed/>}{tab==='test'&&<TestMessage {...props}/>}
  </>
}

function TestMessage(props:ModuleProps) {
  const list=useData<Item[]>('/members?limit=250',props.revision)
  const [member,setMember]=useState('')
  const [channel,setChannel]=useState('whatsapp')
  const [event,setEvent]=useState('announcement')
  const [body,setBody]=useState('')
  const [preview,setPreview]=useState('')
  const payload={member_id:Number(member),channel,event,body:body.trim()||null}
  return <div className="card padded"><div className="card-heading"><div><h2>Message preview</h2><p>Choose a recipient and render the template before sending.</p></div></div>
    <form onSubmit={submit=>{submit.preventDefault();props.launch(async()=>{const reply=await mutate<{body:string}>('/automation/preview','POST',payload);setPreview(reply.body)})}}>
    <div className="form-grid">
      <label><span>Member</span><select required value={member} onChange={change=>{setMember(change.target.value);setPreview('')}}><option value="">Select a member</option>{list.data?.map(row=><option value={row.id} key={row.id}>{row.name}</option>)}</select></label>
      <label><span>Channel</span><select value={channel} onChange={change=>{setChannel(change.target.value);setPreview('')}}>{Object.entries(channelInfo).map(([key,info])=><option value={key} key={key}>{info.name}</option>)}</select></label>
      <label><span>Message type</span><select value={event} onChange={change=>{setEvent(change.target.value);setPreview('')}}>{eventOptions.map(row=><option value={row.value} key={row.value}>{row.label}</option>)}</select></label>
      {(props.user.demo||channel==='email') && <label className="span-two"><span>Custom message (optional)</span><textarea rows={3} value={body} onChange={change=>{setBody(change.target.value);setPreview('')}}/></label>}
    </div>
    <div className="detail-actions"><button className="button secondary">Preview message</button>{preview&&<button type="button" className="button primary" onClick={()=>props.open({title:'Send this message?',subtitle:props.user.demo?'The worker will simulate delivery and log the result.':'The worker will send this message if the member has opted in.',content:<div className="inset pre">{preview}</div>,submit:'Queue message',save:()=>mutate('/automation/send','POST',payload)})}><Send size={16}/> Queue message</button>}</div>
    {list.error&&<p className="error">{list.error}</p>}
    </form>{preview&&<p className="inset pre">{preview}</p>}</div>
}

export function Notifications(props:ModuleProps & {embed?:boolean}) {
  const [group,setGroup]=useState('')
  const [channel,setChannel]=useState('')
  const [page,setPage]=useState(0)
  const params=new URLSearchParams({offset:String(page*100),...(group?{group}:{}),...(channel?{channel}:{})})
  const {data,error}=useData<Item[]>('/notifications?'+params,props.revision)
  const detail=async (row:Item)=>{
    const logs=await api<Item[]>('/notifications/'+row.id+'/logs')
    props.open({title:eventNames[row.event] || pretty(row.event),subtitle:row.member+' · '+(row.mobile||'')+' · '+(channelInfo[row.channel as keyof typeof channelInfo]?.name || row.channel),content:<>
      <div className="inset pre">{row.body}</div>
      <div className="stack-list">{logs.map(l=><div key={l.id}><div><b>{pretty(l.status)}</b><small>{stamp(l.created_at)} {l.detail||''}</small></div></div>)}</div>
    </>})
  }
  return <>{!props.embed&&<Heading title="Notification history" description="Inspect messages, delivery results, and retryable failures."><button className="button primary" onClick={()=>props.go('automation/test')}><Send size={16}/> Send reminder</button></Heading>}
    <div className="card"><div className="toolbar">
      <select value={group} aria-label="Delivery status" onChange={event=>{setGroup(event.target.value);setPage(0)}}><option value="">All statuses</option>{options(['successful','failed','pending']).map(o=><option value={o.value} key={o.value}>{o.label}</option>)}</select>
      <select value={channel} aria-label="Notification channel" onChange={event=>{setChannel(event.target.value);setPage(0)}}><option value="">All channels</option>{Object.entries(channelInfo).map(([key,info])=><option value={key} key={key}>{info.name}</option>)}</select>
    </div>
    <Load error={error}>{data&&(data.length?<Table headings={['Recipient','Message','Channel','Status','Sent at','Failure reason','']}>{data.map(row=><tr key={row.id}>
      <td><b>{row.member}</b><small className="cell-caption">{row.mobile}</small></td><td><button className="text-button" onClick={()=>props.launch(()=>detail(row))}>{eventNames[row.event] || pretty(row.event)}</button><small className="cell-caption truncate" title={row.body}>{row.body}</small></td>
      <td>{channelInfo[row.channel as keyof typeof channelInfo]?.name || row.channel}</td><td><Badge state={row.status}/></td><td>{stamp(row.sent_at)}</td><td>{row.failure_reason||'—'}</td>
      <td>{row.status==='failed'&&<button className="button small secondary" onClick={()=>props.open({title:'Retry failed message?',subtitle:row.member,submit:'Retry message',save:()=>mutate('/notifications/'+row.id+'/retry','POST')})}>Retry</button>}</td></tr>)}</Table>:<Empty>No notifications match this filter.</Empty>)}</Load>
    <div className="table-footer"><button className="button small secondary" aria-label="Previous page" disabled={page===0} onClick={()=>setPage(page-1)}><ChevronLeft size={16}/></button><span>Page {page+1}</span><button className="button small secondary" aria-label="Next page" disabled={data?.length!==100} onClick={()=>setPage(page+1)}><ChevronRight size={16}/></button></div>
    </div></>
}

const reportLabels={
  'daily-collections':'Daily collections','monthly-revenue':'Monthly revenue','pending-fees':'Pending fees',
  'expired-memberships':'Expired memberships','upcoming-expiry':'Upcoming expiry',attendance:'Attendance',registrations:'Member registrations',members:'Member directory',
}

export function Reports(props:ModuleProps) {
  const [format,setFormat]=useState('csv')
  const [start,setStart]=useState('')
  const [end,setEnd]=useState('')
  const query=new URLSearchParams({format,...(start?{from_date:start}:{}),...(end?{to_date:end}:{})})
  return <><Heading title="Reports" description="Download gym reports for analysis and record keeping."/ ><div className="card toolbar report-filters">
    <label><span>From</span><input type="date" value={start} onChange={event=>setStart(event.target.value)}/></label><label><span>To</span><input type="date" value={end} onChange={event=>setEnd(event.target.value)}/></label><label><span>Format</span><select value={format} onChange={event=>setFormat(event.target.value)}><option value="csv">CSV</option><option value="xlsx">Excel</option><option value="pdf">PDF</option></select></label></div>
    <div className="tile-grid">{Object.entries(reportLabels).map(([slug,label])=><article className="card padded report-tile" key={slug}><span className="metric-icon purple"><FileText size={18}/></span><h2>{label}</h2><button className="button secondary small" onClick={()=>props.launch(()=>file('/reports/'+slug+'?'+query.toString()))}><Download size={15}/> Download</button></article>)}</div></>
}

export function Settings(props:ModuleProps) {
  const {data,error}=useData<Item>('/settings',props.revision)
  if(!data) return <Load error={error}/>
  const changePassword=()=>props.open({title:'Change password',subtitle:'Use at least 12 characters. Existing sessions will expire.',
    fields:[input('current_password','Current password','password',true),input('new_password','New password','password',true)],
    save:async values=>{const result=await mutate<{access_token:string}>('/settings/password','PUT',values);setToken(result.access_token)}})
  return <><Heading title="Settings" description="Manage your gym profile, owner sign-in, and notification connections."/>
    <div className="tile-grid"><article className="card padded"><div className="card-heading"><div><h2>Gym profile</h2><p>{data.timezone}</p></div><button className="button small secondary" onClick={()=>props.open({
      title:'Edit gym profile',fields:[text('gym_name','Gym name',true),text('name','Owner name',true),input('email','Owner email','email',true)],defaults:data,
      save:values=>mutate('/settings','PUT',{name:values.name,email:values.email,gym_name:values.gym_name})})}>Edit</button></div>
      <div className="detail-grid"><div><small>Gym</small><b>{data.gym_name}</b></div><div><small>Owner</small><b>{data.name}</b></div><div><small>Sign-in email</small><b>{data.email}</b></div></div><button className="button secondary" onClick={changePassword}>Change password</button></article>
    <article className="card padded"><div className="card-heading"><div><h2>Notification providers</h2><p>{data.demo?'Demo mode simulates deliveries.':'Live delivery uses provider credentials from the server.'}</p></div></div>
      <div className="stack-list">{Object.entries(channelInfo).map(([key,{icon:Icon,name}])=><div key={key}><b className="provider-name"><Icon size={16}/>{name}</b><Badge state={data.demo?'simulated':data.providers[key]?'active':'inactive'}/></div>)}</div>
      <button className="button secondary" onClick={()=>props.go('automation')}>Manage automation <ArrowUpRight size={15}/></button></article></div></>
}
