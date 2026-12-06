import { useCallback, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { ArrowDownToLine, ArrowRight, Bell, Building2, CalendarCheck, ChevronDown, ChevronLeft, ChevronRight, CircleHelp, ClipboardList, CreditCard, Dumbbell, LayoutDashboard, LogOut, Menu, Moon, Search, Settings2, ShieldCheck, Sun, UserRound, Users, Zap } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { api, day, money, mutate, setToken, token } from './api'
import type { Dashboard as DashboardData, User } from './api'
import Dashboard from './dashboard'
import { memberDetail, memberForm, paymentForm } from './actions'
import { Attendance, Members, Payments, Plans } from './modules'
import type { ModuleProps } from './modules'
import { AutomationCenter, Notifications, Reports, Settings } from './control'
import { Badge, Empty, Load, Modal, Toast } from './ui'
import type { ViewModal } from './ui'
import './styles.css'

type Nav = { id: string; label: string; icon: LucideIcon; group: string }
const nav: Nav[] = [
  {id:'dashboard',label:'Overview',icon:LayoutDashboard,group:'Workspace'},
  {id:'members',label:'Members',icon:Users,group:'Workspace'},
  {id:'plans',label:'Membership plans',icon:ClipboardList,group:'Workspace'},
  {id:'payments',label:'Payments',icon:CreditCard,group:'Workspace'},
  {id:'attendance',label:'Attendance',icon:CalendarCheck,group:'Workspace'},
  {id:'automation',label:'Automation center',icon:Zap,group:'Automation'},
  {id:'notifications',label:'Notification history',icon:Bell,group:'Automation'},
  {id:'reports',label:'Reports',icon:ArrowDownToLine,group:'Business'},
  {id:'settings',label:'Settings',icon:Settings2,group:'Business'},
]
const demoPassword = 'DemoStudio2026!'
const actionTitles: Record<string,string> = {due:'Fees due today',expiring:'Memberships expiring today',overdue:'Overdue payments',failed:'Failed notifications',birthday:'Today’s birthdays',renewal:'Upcoming renewals'}

function Brand() {
  return <div className="brand"><span className="brand-mark"><Dumbbell size={22} strokeWidth={2.35}/></span><span><b>Form<span>&</span>Force</b><small>GYM MANAGEMENT</small></span></div>
}

function SignIn({demo,login}:{demo:boolean;login:(email:string,password:string)=>Promise<void>}) {
  const [email,setEmail]=useState('')
  const [password,setPassword]=useState('')
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(false)
  const handle=async (email: string, password: string)=>{
    setBusy(true);setError('')
    try { await login(email,password) } catch (error) { setError((error as Error).message) } finally { setBusy(false) }
  }
  return <div className="login-screen"><div className="login-graphic"><Brand/><div className="login-message"><span className="hero-icon"><Zap size={22}/></span><h1>Run your gym.<br/>Keep members moving.</h1><p>Memberships, payments, attendance and automatic reminders in one workspace.</p></div><div className="hero-orbit orbit-one"/><div className="hero-orbit orbit-two"/></div>
    <div className="login-body"><form onSubmit={event=>{event.preventDefault();void handle(email,password)}}><h1>Sign in</h1><p>Access your gym workspace.</p>
      <label><span>Email address</span><input type="email" value={email} onChange={event=>setEmail(event.target.value)} required autoComplete="username"/></label>
      <label><span>Password</span><input type="password" value={password} onChange={event=>setPassword(event.target.value)} required autoComplete="current-password"/></label>
      {error&&<p role="alert" className="error">{error}</p>}<button className="button primary" disabled={busy}>Sign in <ArrowRight size={17}/></button>
      {demo&&<div className="demo-sign-in"><button type="button" className="button secondary" disabled={busy} onClick={()=>void handle('owner@formforce.demo',demoPassword)}>Enter demo workspace</button></div>}
    </form></div></div>
}

function App(){
  const [user,setUser]=useState<User>()
  const [initializing,setInitializing]=useState(true)
  const [demo,setDemo]=useState(false)
  const [page,setPage]=useState(location.hash.slice(1))
  const [search,setSearch]=useState('')
  const [query,setQuery]=useState('')
  const [revision,setRevision]=useState(0)
  const [modal,setModal]=useState<{spec:ViewModal;key:number}>()
  const [toast,setToast]=useState('')
  const [error,setError]=useState('')
  const [mobile,setMobile]=useState(false)
  const [collapsed,setCollapsed]=useState(false)
  const [profile,setProfile]=useState(false)
  const [theme,setTheme]=useState(localStorage.getItem('ff-theme') || 'light')
  const signOut=useCallback(()=>{
    setToken('');sessionStorage.setItem('ff-explicit-signout','true');setUser(undefined);setProfile(false);setModal(undefined)
  },[])
  const login=useCallback(async (email:string,password:string)=>{
    const response=await mutate<{access_token:string;user:User}>('/auth/login','POST',{email,password})
    setToken(response.access_token);setUser(response.user);setDemo(response.user.demo)
  },[])
  useEffect(()=>{
    const start=async()=>{
      try {
        const health=await api<{demo:boolean}>('/health')
        setDemo(health.demo)
        if(token) {
          const current=await api<User>('/auth/me')
          setUser(current);setDemo(current.demo)
        } else if(health.demo&&!sessionStorage.getItem('ff-explicit-signout')) {
          await login('owner@formforce.demo',demoPassword)
        }
      } catch { /* Sign-in remains available when a session has expired or demo data is absent. */ }
      finally { setInitializing(false) }
    }
    void start()
    window.addEventListener('gym:signout',signOut)
    const hash=()=>setPage(location.hash.slice(1))
    window.addEventListener('hashchange',hash)
    return()=>{window.removeEventListener('gym:signout',signOut);window.removeEventListener('hashchange',hash)}
  },[login,signOut])
  useEffect(()=>{document.documentElement.dataset.theme=theme;localStorage.setItem('ff-theme',theme)},[theme])
  useEffect(()=>{
    const onSaved=(event:Event)=>{setRevision(value=>value+1);setModal(undefined);setToast((event as CustomEvent<string>).detail)}
    window.addEventListener('gym:saved',onSaved)
    return()=>window.removeEventListener('gym:saved',onSaved)
  },[])
  const open=(spec:ViewModal)=>setModal(current=>({spec,key:(current?.key||0)+1}))
  const launch=(action:()=>Promise<unknown>)=>{setError('');void action().catch(error=>setError(error.message))}
  const go=(next:string)=>{setPage(next);location.hash=next;setMobile(false);setProfile(false);window.scrollTo(0,0)}
  const themeToggle=()=>setTheme(theme==='light'?'dark':'light')
  const done=()=>{setModal(undefined);setRevision(value=>value+1);setToast('Changes saved');void api<User>('/auth/me').then(setUser).catch(()=>{})}
  if(initializing) return <div className="full-loader"><Brand/><Load/></div>
  if(!user) return <SignIn demo={demo} login={login}/>
  const available=nav
  const current=available.find(item=>item.id===page.split('/')[0])||available[0]
  const add=()=>launch(()=>memberForm(open))
  const showMember=(id:number)=>launch(()=>memberDetail(open,id,launch))
  const props:ModuleProps={user,revision,open,launch,member:showMember,add,query,go}
  const showActions=(kind:string,data:DashboardData)=>{
    const actions=data.actions.filter(action=>!kind||action.kind===kind)
    open({title:actionTitles[kind]||'Today’s important actions',subtitle:day(data.today),content:actions.length?<div className="stack-list">{actions.map((action,index)=><div key={action.member_id+'-'+index}><div><b>{action.name}</b><small>{actionTitles[action.kind]}{action.date?' · '+day(action.date):''}{action.amount?' · '+money(action.amount):''}</small></div><button className="button small secondary" type="button" onClick={()=>showMember(action.member_id)}>View</button></div>)}</div>:<Empty>No actions in this category.</Empty>})
  }
  const elements:Record<string,React.ReactNode>={
    dashboard:<Dashboard name={user.name} revision={revision} go={go} add={add} payment={()=>launch(()=>paymentForm(open))} showActions={showActions} showMember={showMember} />,
    members:<Members {...props}/>,plans:<Plans {...props}/>,payments:<Payments {...props}/>,
    attendance:<Attendance {...props}/>,automation:<AutomationCenter {...props} key={page} initialTab={page==='automation/test'?'test':undefined}/>,
    notifications:<Notifications {...props}/>,reports:<Reports {...props}/>,settings:<Settings {...props}/>,
  }
  return <div className={'app-shell'+(collapsed?' collapsed':'')+(mobile?' mobile-open':'')}>
    {mobile&&<button className="mobile-backdrop" aria-label="Close navigation" onClick={()=>setMobile(false)}/>}
    <aside className="sidebar"><div className="sidebar-top"><button className="brand-button" aria-label="Go to workspace home" onClick={()=>go(available[0].id)}><Brand/></button></div>
      <button className="gym-selector" onClick={()=>open({title:user.gym||'Gym workspace',subtitle:user.timezone||'Gym administration',content:<div className="inset"><Badge state={user.demo?'simulated':'active'}/> {user.demo?'Demo workspace':'Live workspace'}</div>})}><span className="gym-icon"><Building2 size={16}/></span><span><b>{user.gym||'Gym workspace'}</b><small>Gym workspace</small></span><ChevronDown size={14}/></button>
      <nav aria-label="Workspace"><div>{[...new Set(available.map(item=>item.group))].map(group=><div className="nav-group" key={group}><div className="nav-label">{group}</div>{available.filter(item=>item.group===group).map(({id,label,icon:Icon})=><button key={id} className={'nav-item '+(current.id===id?'current':'')} aria-current={current.id===id?'page':undefined} title={label} onClick={()=>go(id)}><Icon size={18}/><span>{label}</span>{id==='automation'&&<i/>}</button>)}</div>)}</div></nav>
      <div className="sidebar-bottom"><button className="nav-item" onClick={()=>open({title:'Workspace help',content:<p>Use Members to register or renew a membership, Payments to record collections, and Automation center to review reminders and delivery history.</p>})}><CircleHelp size={18}/><span>Help & support</span></button>
        <button className="sidebar-collapse nav-item" onClick={()=>setCollapsed(!collapsed)} aria-label={collapsed?'Expand sidebar':'Collapse sidebar'}>{collapsed?<ChevronRight size={18}/>:<ChevronLeft size={18}/>}<span>Collapse sidebar</span></button></div>
    </aside>
    <div className="workspace"><header className="topbar"><div className="breadcrumbs"><button className="icon-button mobile-menu" aria-label="Open navigation" onClick={()=>setMobile(true)}><Menu size={21}/></button><span>Workspace</span><ChevronRight size={13}/><b>{current.label}</b></div><div className="top-actions">
      {available.some(item=>item.id==='members')&&<form className="global-search" onSubmit={event=>{event.preventDefault();setQuery(search);go('members')}}><Search size={17}/><input aria-label="Search workspace members" placeholder="Search members…" value={search} onChange={event=>setSearch(event.target.value)}/><button title="Search members" aria-label="Search members"><ArrowRight size={14}/></button></form>}
      <button className="icon-button top-icon" aria-label={theme==='light'?'Dark theme':'Light theme'} onClick={themeToggle}>{theme==='light'?<Moon size={19}/>:<Sun size={19}/>}</button>
      {available.some(item=>item.id==='notifications')&&<button className="icon-button top-icon alert-button" aria-label="Notifications" onClick={()=>go('notifications')}><Bell size={19}/><i/></button>}
      <div className="profile-wrap"><button className="profile" onClick={()=>setProfile(!profile)} aria-expanded={profile}><span className="profile-avatar">{user.name.split(' ').slice(0,2).map(part=>part[0]).join('')}</span><span><b>{user.name}</b><small>Gym owner</small></span><ChevronDown size={14}/></button>
      {profile&&<div className="profile-menu"><span>{user.email}</span><button className="nav-item" onClick={()=>{setProfile(false);open({title:user.name,subtitle:user.email,content:<div className="inset"><UserRound size={17}/> {user.gym||'Gym workspace'}</div>})}}><UserRound size={16}/> Profile</button><button className="nav-item" onClick={signOut}><LogOut size={16}/> Sign out</button></div>}</div>
    </div></header>
    <main className="workspace-content">{error&&<div className="state error" role="alert">{error}<button className="button small secondary" onClick={()=>setError('')}>Dismiss</button></div>}
      {elements[current.id]}
      <footer className="workspace-footer"><span>Form & Force</span>{user.demo&&<span><ShieldCheck size={14}/> Demo mode · messages are simulated</span>}</footer>
    </main></div>
    {modal&&<Modal key={modal.key} spec={modal.spec} close={()=>setModal(undefined)} done={done}/>}
    {toast&&<Toast message={toast} dismiss={()=>setToast('')}/>}
  </div>
}
createRoot(document.getElementById('root')!).render(<App/>)
