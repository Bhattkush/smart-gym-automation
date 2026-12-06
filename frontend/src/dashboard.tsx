import { useState } from 'react'
import { Activity, ArrowDownRight, ArrowRight, ArrowUpRight, CalendarDays, ChevronDown, CircleAlert, Clock3, Gift, IndianRupee, Plus, ScanLine, Users, Zap } from 'lucide-react'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis, PieChart, Pie, Cell } from 'recharts'
import type { Dashboard as DashboardData } from './api'
import { day, money } from './api'
import { Avatar, Badge, Empty, Load, Table, useData } from './ui'

const palette = ['#7953eb', '#b9a5fb', '#3bd3b1', '#f6be72', '#4b77e6', '#df8fce']
const actionLabels = [
  { key: 'due', label: 'Fees due today', Icon: IndianRupee, tone: 'amber' },
  { key: 'expiring', label: 'Memberships expiring today', Icon: Clock3, tone: 'purple' },
  { key: 'overdue', label: 'Overdue payments', Icon: CircleAlert, tone: 'pink' },
  { key: 'failed', label: 'Failed notifications', Icon: Zap, tone: 'rose' },
  { key: 'birthday', label: 'Today’s birthdays', Icon: Gift, tone: 'blue' },
  { key: 'renewal', label: 'Upcoming renewals', Icon: CalendarDays, tone: 'mint' },
]

export default function Dashboard({ name, revision, go, add, payment, showActions, showMember }: {
  name: string; revision: number; go: (page: string) => void; add: () => void
  payment: () => void; showActions: (kind: string, data: DashboardData) => void; showMember: (id: number) => void
}) {
  const { data, error } = useData<DashboardData>('/dashboard', revision)
  const [range, setRange] = useState('6')
  if (!data) return <Load error={error}/>
  const metrics = [
    { label: 'Total members', value: data.members, Icon: Users, color: 'purple', meta: data.active + ' active members', suffix: data.registrations + ' new this month', trend: true },
    { label: 'Monthly revenue', value: money(data.collections_month), Icon: IndianRupee, color: 'mint', meta: money(data.collections_today) + ' collected today' },
    { label: 'Today’s attendance', value: data.visits_today, Icon: Activity, color: 'blue', meta: data.present + ' currently in gym' },
    { label: 'Pending fees', value: money(data.pending), Icon: Clock3, color: 'amber', meta: data.overdue + ' members overdue' },
  ]
  const dateLabel = new Intl.DateTimeFormat('en-IN', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }).format(new Date(data.today + 'T12:00:00'))
  return <div className="dashboard">
    <section className="overview-heading"><div><div className="date-label"><CalendarDays size={14}/>{dateLabel}</div><h1>Welcome back, {name.split(' ')[0]}<span>.</span></h1><p>Here’s what’s happening at your gym today.</p></div>
      <div className="heading-actions"><button className="button secondary" onClick={payment}><IndianRupee size={16}/> Record payment</button><button className="button primary" onClick={add}><Plus size={17}/> Add member</button></div></section>
    <section className="automation-hero">
      <div className="hero-orbit orbit-one"/><div className="hero-orbit orbit-two"/><div className="hero-orbit orbit-three"/>
      <div className="hero-content"><div className="hero-title"><span className="hero-icon"><Zap size={19} fill="currentColor"/></span><h2>Automation is {data.automation_active ? 'on' : 'paused'}</h2><span className={'hero-status ' + (data.automation_active ? '' : 'hero-paused')}><i/>{data.automation_active ? 'Active' : 'Paused'}</span></div>
        <p>{data.automation_active ? 'Fee reminders, renewals, and birthday wishes run in the background.' : 'Automatic messages will resume when you turn automation back on.'}</p></div>
      <button className="hero-link" onClick={() => go('automation')}>Automation center <ArrowRight size={16}/></button>
    </section>
    <section className="kpi-grid" aria-label="Gym metrics">{metrics.map(({label,value,Icon,color,meta,suffix,trend}) => <article className="card kpi" key={label}>
      <div className="kpi-head"><span className={'metric-icon ' + color}><Icon size={18}/></span><span>{label}</span></div>
      <strong>{value}</strong><div className="kpi-foot"><span>{meta}</span>{trend && <small><ArrowUpRight size={12}/>{suffix}</small>}</div>
    </article>)}</section>
    <section className="main-grid">
      <article className="card chart-card"><div className="card-heading"><div><h2>Revenue overview</h2><p>Collections after refunds</p></div><label className="range"><select value={range} onChange={event => setRange(event.target.value)} aria-label="Revenue period"><option value="6">Last 6 months</option><option value="3">Last 3 months</option></select><ChevronDown size={13}/></label></div>
        <div className="chart-stat"><strong>{money(data.collections_month)}</strong><span><i/> This month</span></div>
        <div className="chart-body"><ResponsiveContainer width="100%" height="100%"><AreaChart data={data.revenue.slice(-Number(range)).map(item => ({...item, amount:Number(item.amount)}))} margin={{ top: 12, left: -6, right: 12, bottom: 1 }}>
          <defs><linearGradient id="revenue-gradient" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#8e66f5" stopOpacity={0.28}/><stop offset="100%" stopColor="#8e66f5" stopOpacity={0.015}/></linearGradient></defs>
          <CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="4 4"/>
          <XAxis dataKey="month" axisLine={false} tickLine={false} tick={{fill:'var(--muted)', fontSize:11}} tickMargin={11}/>
          <YAxis width={58} axisLine={false} tickLine={false} tick={{fill:'var(--muted)', fontSize:11}} tickFormatter={value => value === 0 ? '₹0' : '₹' + (value >= 1000 ? value / 1000 + 'k' : value)}/>
          <Tooltip formatter={value => [money(Number(value)), 'Revenue']} contentStyle={{background:'var(--surface)', borderColor:'var(--line)', borderRadius:10, color:'var(--ink)'}}/>
          <Area isAnimationActive={false} dataKey="amount" type="monotone" stroke="#8b5cf6" strokeWidth={3} fill="url(#revenue-gradient)" dot={{r:3,fill:'#8b5cf6',stroke:'var(--surface)',strokeWidth:1.5}} activeDot={{r:6}}/>
        </AreaChart></ResponsiveContainer></div>
      </article>
      <article className="card actions-card"><div className="card-heading"><div><h2>Today’s tasks</h2><p>Due dates, reminders, and renewals</p></div><span className="metric-icon purple"><Zap size={17}/></span></div>
        <div className="action-list">{actionLabels.map(({key,label,Icon,tone}) => <button className="action-row" key={key} onClick={() => showActions(key, data)}><span className={'mini-icon ' + tone}><Icon size={15}/></span><span>{label}</span><b>{data.action_counts[key] || 0}</b><ArrowRight size={14} className="row-arrow"/></button>)}</div>
        <button className="text-button action-link" onClick={() => showActions('', data)}>View all actions <ArrowRight size={14}/></button>
      </article>
    </section>
    <section className="main-grid bottom-grid">
      <article className="card recent-card"><div className="card-heading"><div><h2>Recent members</h2><p>Latest registrations and memberships</p></div><button className="button small secondary" onClick={() => go('members')}>View all <ArrowUpRight size={14}/></button></div>
        {!data.recent.length ? <Empty/> : <Table headings={['Member','Plan','Status','Expiry date']}>{data.recent.slice(0,5).map((member,index) => <tr key={member.id}><td><button className="member-cell" onClick={() => showMember(member.id)}><Avatar name={member.name} index={index}/><span><b>{member.name}</b><small>{member.code}</small></span></button></td><td>{member.membership?.plan || '—'}</td><td><Badge state={member.status}/></td><td>{day(member.membership?.expiry)}</td></tr>)}</Table>}
      </article>
      <article className="card mix-card"><div className="card-heading"><div><h2>Membership mix</h2><p>Active members by plan</p></div></div>
        {data.distribution.length ? <><div className="pie"><ResponsiveContainer width="100%" height="100%"><PieChart><Pie isAnimationActive={false} data={data.distribution} dataKey="value" nameKey="name" innerRadius={51} outerRadius={70} paddingAngle={3} stroke="none">{data.distribution.map((item,index) => <Cell key={item.name} fill={palette[index % palette.length]}/>)}</Pie><Tooltip/></PieChart></ResponsiveContainer><div className="pie-label"><strong>{data.active}</strong><small>active</small></div></div>
        <div className="legend">{data.distribution.map((item,index) => <span key={item.name}><i style={{background:palette[index % palette.length]}}/>{item.name}<b>{item.value}</b></span>)}</div></> : <Empty/>}
      </article>
    </section>
    <section className="main-grid bottom-grid">
      <article className="card padded"><div className="card-heading"><div><h2>Attendance this week</h2><p>Daily check-ins</p></div><button className="button small secondary" onClick={() => go('attendance')}><ScanLine size={15}/> Attendance</button></div>
        <div className="week-bars">{data.week.map(item => <div key={item.day}><span>{item.visits}</span><i style={{height: 10 + item.visits / Math.max(1, ...data.week.map(w => w.visits)) * 65}}/>{item.day}</div>)}</div>
      </article>
      <article className="card padded"><div className="card-heading"><div><h2>Membership health</h2><p>Current membership activity</p></div></div><div className="health-line"><ArrowDownRight size={17}/><span>Expired memberships</span><b>{data.expired}</b></div><div className="health-line"><CalendarDays size={17}/><span>Upcoming expiries</span><b>{data.expiring_soon}</b></div></article>
    </section>
  </div>
}
