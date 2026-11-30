import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { Brand } from './Auth'
import { ApiError, date, errorText, request, statuses, type Detail, type Message, type Status, type Ticket, type User } from './api'

type View = { page: 'list' | 'create' } | { page: 'detail'; id: string }

function Badge({ status }: { status: Status }) {
  return <span className={`badge badge-${status}`}>{statuses[status]}</span>
}

function TicketForm({ cancel, create }: {
  cancel: () => void; create: (subject: string, description: string) => Promise<void>
}) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const subject = String(data.get('subject')).trim()
    const description = String(data.get('description')).trim()
    if (!subject || !description) { setError('Enter a subject and describe your request.'); return }
    setBusy(true)
    setError('')
    try { await create(subject, description) }
    catch (error) { setError(errorText(error)) }
    finally { setBusy(false) }
  }
  return <form className="panel editor" onSubmit={submit}>
    {error && <p className="error" role="alert">{error}</p>}
    <label>Subject<input name="subject" required maxLength={200} /></label>
    <label>Description<textarea name="description" rows={7} required maxLength={10000} /></label>
    <div className="actions">
      <button type="button" className="secondary" disabled={busy} onClick={cancel}>Cancel</button>
      <button className="primary" disabled={busy}>{busy ? 'Creating…' : 'Create ticket'}</button>
    </div>
  </form>
}

function Conversation({ ticket, user, reply, update, refresh }: {
  ticket: Detail; user: User; reply: (body: string) => Promise<void>;
  update: (status: Status) => Promise<void>; refresh: () => void
}) {
  const [draft, setDraft] = useState('')
  const [pendingStatus, setPendingStatus] = useState<Status | null>(null)
  const status = pendingStatus ?? ticket.status
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function save(action: () => Promise<void>) {
    setBusy(true); setError('')
    try { await action() }
    catch (error) { setError(errorText(error)) }
    finally { setBusy(false) }
  }

  return <>
    <section className="panel overview" aria-label="Ticket details">
      <div className="metadata"><Badge status={ticket.status} /><span>Opened {date(ticket.created_at)}</span></div>
      <p className="preserved">{ticket.description}</p>
      {user.role === 'admin' && <div className="status-controls">
        <label>Status<select value={status} disabled={confirm || busy} onChange={event => setPendingStatus(event.target.value as Status)}>
          {Object.entries(statuses).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select></label>
        <button className="secondary" disabled={busy || confirm || ticket.status === status} onClick={() => setConfirm(true)}>Update status</button>
      </div>}
      {confirm && <div className="confirmation">
        <p>Change the status to <strong>{statuses[status]}</strong>?</p>
        <div className="actions">
          <button className="secondary" disabled={busy} onClick={() => setConfirm(false)}>Cancel</button>
          <button className="primary" disabled={busy} onClick={() => void save(async () => {
            await update(status)
            setPendingStatus(null)
            setConfirm(false)
          })}>Confirm change</button>
        </div>
      </div>}
    </section>
    <section className="panel conversation" aria-labelledby="conversation-heading">
      <header className="section-heading"><h2 id="conversation-heading">Conversation</h2>
        <button className="secondary" disabled={busy || confirm} onClick={refresh}>Refresh conversation</button></header>
      {ticket.messages.length === 0 && <p className="muted">No messages yet.</p>}
      {ticket.messages.map(message => {
        const own = message.author_id === user.id
        return <article key={message.id} className={own ? 'message message-own' : 'message'}>
          <div className="metadata">
            <strong>{own ? 'You' : message.author_id === ticket.owner_id ? 'Student' : 'Support'}</strong>
            <time dateTime={message.created_at}>{date(message.created_at)}</time>
          </div>
          <p className="preserved">{message.body}</p>
        </article>
      })}
      {error && <p className="error" role="alert">{error}</p>}
      <form className="reply" onSubmit={event => {
        event.preventDefault()
        if (draft.trim()) void save(async () => { await reply(draft.trim()); setDraft('') })
      }}>
        <label>Message<textarea rows={3} value={draft} onChange={event => setDraft(event.target.value)}
          required maxLength={5000} placeholder="Write a message…" /></label>
        <div className="actions"><button className="primary" disabled={busy || confirm || !draft.trim()}>Send message</button></div>
      </form>
    </section>
  </>
}

export default function Dashboard({ user, token, onExpired, onLogout }: {
  user: User; token: string; onExpired: () => void; onLogout: () => Promise<void>
}) {
  const [view, setView] = useState<View>({ page: 'list' })
  const [tickets, setTickets] = useState<Ticket[] | null>(null)
  const [detail, setDetail] = useState<Detail | null>(null)
  const [listError, setListError] = useState('')
  const [detailError, setDetailError] = useState('')
  const [filter, setFilter] = useState('all')
  const [query, setQuery] = useState('')
  const [reload, setReload] = useState(0)
  const [signOut, setSignOut] = useState(false)
  const [signOutBusy, setSignOutBusy] = useState(false)
  const [signOutError, setSignOutError] = useState('')
  const admin = user.role === 'admin'
  const selected = view.page === 'detail' ? view.id : null

  const call = useCallback(async <T,>(path: string, options?: Parameters<typeof request>[1]) => {
    try { return await request<T>(path, { ...options, token }) }
    catch (error) {
      if (!options?.signal?.aborted && error instanceof ApiError && error.status === 401) onExpired()
      throw error
    }
  }, [onExpired, token])

  useEffect(() => {
    if (view.page !== 'list') return
    const controller = new AbortController()
    setListError('')
    void call<Ticket[]>('/api/tickets', { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setTickets(data) })
      .catch(error => { if (!controller.signal.aborted) setListError(errorText(error)) })
    return () => controller.abort()
  }, [call, reload, view.page])

  useEffect(() => {
    if (!selected) return
    const controller = new AbortController()
    setDetailError('')
    void call<Detail>(`/api/tickets/${selected}`, { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setDetail(data) })
      .catch(error => { if (!controller.signal.aborted) setDetailError(errorText(error)) })
    return () => controller.abort()
  }, [call, reload, selected])

  function openTicket(id: string) {
    setDetail(null)
    setDetailError('')
    setView({ page: 'detail', id })
  }

  const active = detail?.id === selected ? detail : null
  const term = query.trim().toLowerCase()
  const filtered = tickets?.filter(ticket => (filter === 'all' || filter === ticket.status)
    && (!term || ticket.subject.toLowerCase().includes(term) || ticket.id.includes(term)))
  const refresh = () => setReload(value => value + 1)
  const showList = () => setView({ page: 'list' })

  return <div className="workspace">
    <aside className="sidebar">
      <Brand />
      <nav aria-label="Workspace">
        <button className={view.page !== 'create' ? 'current' : ''} onClick={showList}>{admin ? 'All tickets' : 'My tickets'}</button>
        {!admin && <button className={view.page === 'create' ? 'current' : ''} onClick={() => setView({ page: 'create' })}>New ticket</button>}
      </nav>
      <div className="account"><span className="avatar" aria-hidden="true">{user.username.slice(0, 2).toUpperCase()}</span>
        <div><strong>{user.username}</strong><small>{admin ? 'Administrator' : 'Student'}</small></div></div>
      <button className="sign-out" onClick={() => { setSignOutError(''); setSignOut(true) }}>Sign out</button>
    </aside>
    <main className="work-area">
      {signOut && <section className="confirmation" aria-label="Confirm sign out">
        <p>Sign out of UniDesk?</p>
        {signOutError && <p className="error" role="alert">{signOutError}</p>}
        <div className="actions">
          <button className="secondary" disabled={signOutBusy} onClick={() => setSignOut(false)}>Stay signed in</button>
          <button className="primary" disabled={signOutBusy} onClick={async () => {
            setSignOutBusy(true); setSignOutError('')
            try { await onLogout() }
            catch (error) { setSignOutError(errorText(error)) }
            finally { setSignOutBusy(false) }
          }}>Confirm sign out</button>
        </div>
      </section>}
      {view.page !== 'list' && <button className="text-button back" onClick={showList}>← Back to tickets</button>}
      <header className="work-heading">
        <div><h1>{view.page === 'list' ? admin ? 'Support overview' : 'My tickets'
          : view.page === 'create' ? 'New ticket' : active?.subject ?? 'Ticket details'}</h1>
          {active && <p className="muted ticket-id">Ticket {active.id}</p>}</div>
        {view.page === 'list' && !admin && <button className="primary" onClick={() => setView({ page: 'create' })}>+ New ticket</button>}
      </header>

      {view.page === 'list' && <>
        {admin && tickets && <div className="metrics" aria-label="Ticket statistics">
          {Object.keys(statuses).map(key => <div className="panel metric" key={key}>
            <Badge status={key as Status} /><strong>{tickets.filter(ticket => ticket.status === key).length}</strong>
          </div>)}
        </div>}
        <section className="panel ticket-list" aria-label="Tickets">
          <div className="toolbar">
            <label>Search<input type="search" value={query} placeholder="Subject or ticket ID" onChange={event => setQuery(event.target.value)} /></label>
            <label>Filter by status<select value={filter} onChange={event => setFilter(event.target.value)}>
              <option value="all">All statuses</option>
              {Object.entries(statuses).map(([key, value]) => <option key={key} value={key}>{value}</option>)}
            </select></label>
            <button className="secondary" onClick={refresh}>Refresh</button>
          </div>
          {listError ? <p className="error" role="alert">{listError}</p>
            : !filtered ? <p className="empty" role="status">Loading tickets…</p>
            : filtered.length === 0 ? <p className="empty">{tickets?.length ? 'No tickets match your filters.' : 'No tickets yet.'}</p>
            : <ul className="ticket-rows">{filtered.map(ticket => <li key={ticket.id}>
              <button className="ticket-row" onClick={() => openTicket(ticket.id)}>
                <span><strong>{ticket.subject}</strong><small>{date(ticket.created_at)}</small></span>
                <Badge status={ticket.status} /><span aria-hidden="true">›</span>
              </button>
            </li>)}</ul>}
        </section>
      </>}
      {view.page === 'create' && <TicketForm cancel={showList} create={async (subject, description) => {
        const ticket = await call<Ticket>('/api/tickets', { method: 'POST', body: { subject, description } })
        setFilter('all'); setQuery(''); openTicket(ticket.id)
      }} />}
      {view.page === 'detail' && (detailError ? <div className="panel editor">
        <p className="error" role="alert">{detailError}</p><button className="secondary" onClick={refresh}>Retry</button>
      </div> : active ? <Conversation key={active.id} ticket={active} user={user} refresh={refresh}
        reply={async body => {
          const message = await call<Message>(`/api/tickets/${active.id}/messages`, { method: 'POST', body: { body } })
          setDetail(current => current?.id === active.id ? { ...current, messages: [...current.messages, message] } : current)
        }}
        update={async status => {
          const ticket = await call<Ticket>(`/api/admin/tickets/${active.id}/status`, { method: 'PATCH', body: { status } })
          setDetail(current => current?.id === active.id ? { ...current, ...ticket } : current)
        }}
      /> : <p role="status">Loading ticket…</p>)}
    </main>
  </div>
}
