import { api, day, file, money, mutate, stamp } from './api'
import type { Item } from './api'
import { Badge } from './ui'
import type { Field, OpenModal } from './ui'

export const options = (values: string[]) => values.map(value => ({value, label:value.replaceAll('_',' ').replace(/^./, char => char.toUpperCase())}))
export const records = (rows: Item[], key = 'name') => rows.map(row => ({value:row.id,label:String(row[key])}))
export const text = (name: string, label: string, required = false): Field => ({name,label,required})
export const input = (name: string,label: string,type: string,required = false): Field => ({name,label,type,required})
export const select = (name: string,label: string, choices: Field['options'],required = false): Field => ({name,label,options:choices,required})
export const amount = (name: string,label: string,required = true): Field => ({...input(name,label,'number',required),min:0,step:0.01})
export const nullable = (value: any) => value === '' || value === undefined ? null : value
const consentChannels = ['whatsapp','sms','email']

const renewalFields = (plans: Item[], required = true): Field[] => [
  select('plan_id','Membership plan',records(plans.filter(plan => plan.active)),required),
  input('start','Start date','date'), input('expiry','Expiry override','date'), input('due_on','Fee due date','date'), amount('fee','Fee override',false),
]
function renewalData(values: Item) {
  return { plan_id:Number(values.plan_id), start:nullable(values.start), expiry:nullable(values.expiry),
    due_on:nullable(values.due_on), fee:nullable(values.fee) }
}

export async function memberForm(open: OpenModal, ident?: number) {
  const [plans, member] = await Promise.all([
    api<Item[]>('/plans'), ident ? api<Item>('/members/' + ident) : Promise.resolve(undefined),
  ])
  open({
    title: member ? 'Edit member' : 'Add member', subtitle: 'Enter contact details and record notification consent.',
    fields: [text('name','Full name',true), input('phone','Mobile number','tel',true), input('whatsapp','WhatsApp number','tel'),
      input('email','Email','email'), input('birth_date','Date of birth','date'),
      input('joined','Joining date','date'), select('state','Member status',options(['active','inactive','suspended'])),
      input('notes','Notes','textarea'), ...(!member ? renewalFields(plans,false) : []),
      ...consentChannels.map(channel => input('consent_' + channel, 'Consent for ' + (channel === 'sms' ? 'SMS' : channel), 'checkbox'))],
    defaults: {state:'active',...member,...Object.fromEntries(consentChannels.map(channel => ['consent_'+channel,member?.consent?.includes(channel) || false]))},
    submit: member ? 'Save member' : 'Register member', save: values => {
      const body = Object.fromEntries(['name','phone','whatsapp','email','birth_date','joined','notes','state'].map(key => [key,nullable(values[key])]))
      body.consent = consentChannels.filter(channel => values['consent_' + channel])
      if (!member) body.membership = values.plan_id ? renewalData(values as Item) : null
      return mutate(member ? '/members/' + member.id : '/members', member ? 'PUT' : 'POST', body)
    },
  })
}

export async function renewalForm(open: OpenModal, member: Item) {
  const plans = await api<Item[]>('/plans')
  open({title:'Renew membership',subtitle:member.name,fields:renewalFields(plans),defaults:{plan_id:member.membership?.plan_id},
    submit:'Renew membership', save:values => mutate('/members/' + member.id + '/renew','POST',renewalData(values as Item))})
}

export async function paymentForm(open: OpenModal, membershipId?: number) {
  const balances = await api<Item[]>('/balances')
  const prefilled = balances.find(row => row.id === membershipId)
  open({
    title: 'Record payment', subtitle: balances.length ? 'Record a full or partial payment against an outstanding balance.' : 'There are no outstanding balances.',
    fields: balances.length ? [select('membership_id','Outstanding membership',balances.map(item => ({
      value:item.id,label:item.member + ' · ' + item.plan + ' · ' + money(item.balance),
    })),true),amount('amount','Amount'),select('mode','Payment method',options(['cash','upi','bank','online']),true),
    input('paid_on','Payment date','date'),text('reference','Transaction reference')] : [],
    defaults: {membership_id:prefilled?.id,amount:prefilled?.balance,mode:'upi',reference:'FF-' + crypto.randomUUID()},
    submit:'Record payment',
    save: balances.length ? values => mutate('/payments','POST',{
      membership_id:Number(values.membership_id), amount:values.amount, mode:values.mode,
      paid_on:nullable(values.paid_on), reference:nullable(values.reference),
    }) : undefined,
  })
}

export async function memberDetail(open: OpenModal, id: number, launch: (action: () => Promise<unknown>) => void) {
  const member = await api<Item>('/members/' + id)
  const membership = member.membership
  const command = (action: string) => open({title:action[0].toUpperCase()+action.slice(1)+' membership',
    subtitle:'Update the membership for ' + member.name + '.',submit:action,danger:action === 'cancel',
    save:() => mutate('/members/'+id+'/membership/'+action,'POST')})
  open({title:member.name,subtitle:member.code,content:<>
    <div className="detail-grid"><div><small>Status</small><Badge state={member.status}/></div><div><small>Mobile number</small><b>{member.phone}</b></div>
      <div><small>Current plan</small><b>{membership?.plan || '—'}</b></div><div><small>Expiry date</small><b>{day(membership?.expiry)}</b></div>
      <div><small>Fee balance</small><b>{membership ? money(membership.balance) : '—'}</b></div><div><small>Joined</small><b>{day(member.joined)}</b></div></div>
    <h3>Membership history</h3>
    <div className="stack-list">{member.history.length ? member.history.map((row: Item) => <div key={row.id}><div><b>{row.plan}</b><small>{day(row.start)} to {day(row.expiry)}</small></div><Badge state={row.state}/></div>) : <p>No membership history.</p>}</div>
    {member.notes && <div className="inset pre">{member.notes}</div>}
    <div className="detail-actions">
      <button type="button" className="button primary" disabled={member.status==='archived'} onClick={() => launch(() => renewalForm(open,member))}>Renew</button>
      {Number(membership?.balance) > 0 && <button className="button secondary" type="button" onClick={() => launch(() => paymentForm(open,membership.id))}>Record payment</button>}
      <button className="button secondary" type="button" onClick={() => launch(() => paymentHistory(open, id, member.name, launch))}>Payment history</button>
      <button className="button secondary" type="button" onClick={() => launch(() => visitHistory(open, id, member.name))}>Attendance history</button>
      {member.status!=='archived' && <button className="button secondary" type="button" onClick={() => launch(() => memberForm(open,id))}>Edit profile</button>}
      {membership && ['active','upcoming','frozen','expired'].includes(membership.state) && member.status!=='archived' && <>
        <button className="button secondary" type="button" onClick={() => open({title:'Edit membership',subtitle:member.name,
          fields:[input('start','Start date','date',true),input('expiry','Expiry date','date',true),input('due_on','Fee due date','date',true),amount('fee','Membership fee')],
          defaults:membership,save:values=>mutate('/members/'+id+'/membership','PUT',{start:values.start,expiry:values.expiry,due_on:values.due_on,fee:values.fee})})}>Edit membership</button>
        <button className="button secondary" type="button" onClick={() => command(membership.state === 'frozen' ? 'resume' : 'freeze')} disabled={membership.state === 'expired'}>{membership.state === 'frozen' ? 'Resume' : 'Freeze'}</button>
        <button className="button secondary" type="button" onClick={() => command('cancel')}>Cancel membership</button>
      </>}
      {member.status!=='archived' && <button type="button" className="button secondary" onClick={() => open({title:'Delete member?',subtitle:member.name + ' will be archived and notification consent revoked. Financial and attendance history will remain available.',submit:'Delete member',danger:true,save:() => mutate('/members/'+id,'DELETE')})}>Delete member</button>}
    </div>
  </>})
}

async function paymentHistory(open:OpenModal, id:number, name:string, launch:(action:()=>Promise<unknown>)=>void) {
  const rows=await api<Item[]>('/payments?member_id='+id)
  open({title:'Payment history',subtitle:name,content:<div className="stack-list">{rows.length?rows.map(row=><div key={row.id}><div><b>{money(row.amount)}</b><small>{day(row.paid_on)} · {row.mode.toUpperCase()}</small></div><button type="button" className="button small secondary" onClick={()=>launch(()=>file('/payments/'+row.id+'/receipt'))}>Receipt</button></div>):<p>No payments recorded.</p>}</div>})
}

async function visitHistory(open:OpenModal, id:number, name:string) {
  const rows=await api<Item[]>('/attendance?member_id='+id)
  open({title:'Attendance history',subtitle:name,content:<div className="stack-list">{rows.length?rows.map(row=><div key={row.id}><div><b>{stamp(row.entered_at)}</b><small>{row.exited_at?'Exited '+stamp(row.exited_at):'Checked in'}</small></div></div>):<p>No visits recorded.</p>}</div>})
}
