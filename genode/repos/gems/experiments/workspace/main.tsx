import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { createRoot } from 'react-dom/client'
import { Provider } from 'react-redux'
import { Activity, ArrowUpRight, Bookmark, CheckCircle2, ChevronRight, CircleAlert, Cpu,
    Layers, LibraryBig, Play, SquareTerminal, Trash2 } from 'lucide-react'
import { Mark } from './art'
import { connect, services, store, useLive, type Service } from './services'
import { Library } from './library'

const navigation = [
  {title:'Library', icon: LibraryBig},
  {title:'Console', icon: SquareTerminal},
  {title:'System', icon: Activity},
] as const
type View = typeof navigation[number]['title']
const names: Record<string, string> = {
  panel: 'Folio', js_store: 'Library', js_console: 'Console', js_monitor: 'Monitor',
  js_notices: 'Notifications', js_bus: 'Report server', browser: 'Browser',
}
const clientNames = ['js_store','js_console','js_notices','js_monitor']

function Console({active}: {active: boolean}) {
  const {state, children} = useLive()
  const [source, setSource] = useState('')
  const [log, setLog] = useState<Array<{input: string; output: string; failed: boolean}>>([])
  const [cursor, move] = useState(0)
  const [evaluate, {isLoading}] = services.useEvaluateMutation()
  const input = useRef<HTMLInputElement>(null)
  const trace = useRef<HTMLDivElement>(null)
  const running = !children || children.some(c => c.name === 'js_console' && c.status === 'running')
  useLayoutEffect(() => {
    if (active && !isLoading) input.current?.focus()
    if (trace.current) trace.current.scrollTop = trace.current.scrollHeight
  }, [active, isLoading, log])
  const suggestions = [
    {name:'Read titles', body:'items.map(page => page.title)'},
    {name:'Count pages', body:'items.length'},
    {name:'Edit a note', body:'edit(items[0].url, "Read again")'},
  ]
  async function run() {
    if (!source.trim() || !state || isLoading || !running) return
    const result = await evaluate({source, atRevision: state.revision})
    setLog([...log, {input:source, output:result.data ?? String(result.error), failed:!!result.error}])
    move(log.length + 1)
    setSource('')
  }
  return <div className="view" hidden={!active}>
    <header className="page-head">
      <h1>Console</h1>
      <button disabled={!log.length || isLoading} onClick={() => {setLog([]); move(0)}}
        className="quiet"><Trash2/>Clear history</button>
    </header>
    <section className="session">
      <div className="console-caption">
        <span className="mono"><SquareTerminal/>js_console</span>
        <span className="push">{running ? 'Local V8' : 'Offline'}</span>
      </div>
      <div className="transcript" ref={trace} role="log">
        {!log.length && <div className="intro">
          <b>JavaScript console</b>
          <p>Run an expression in your local V8 service. <code>items</code> contains a copy of your saved pages. Use <code>edit(url, note)</code> to change a note.</p>
          <p>Only run code you trust.</p>
        </div>}
        {log.map((row, i) => <div key={i} className="record">
          <pre><ChevronRight/>{row.input}</pre>
          <pre className={row.failed ? 'failure' : 'output'}>{row.output || '""'}</pre>
        </div>)}
        {isLoading && <div className="record"><pre><ChevronRight/>{source}</pre><p>Waiting for the console…</p></div>}
      </div>
      <form className="command" onSubmit={e => {e.preventDefault(); void run()}}>
        <ChevronRight/>
        <input ref={input} value={source} readOnly={isLoading} onChange={e => setSource(e.target.value)}
          spellCheck={false} autoComplete="off" aria-label="Expression" placeholder="Enter JavaScript"
          onKeyDown={e => {
            if (isLoading || !['ArrowUp','ArrowDown'].includes(e.key)) return
            e.preventDefault()
            const pos = Math.min(log.length, Math.max(0, cursor + (e.key === 'ArrowUp' ? -1 : 1)))
            setSource(log[pos]?.input ?? '')
            move(pos)
          }}/>
        <button className="primary" disabled={!state || isLoading || !source.trim() || !running}>
          <Play/>Run</button>
      </form>
    </section>
    <div className="examples">Try
      {suggestions.map(s => <button className="quiet" key={s.name} title={s.body}
        onClick={() => {setSource(s.body); input.current?.focus()}}
        disabled={isLoading || (s.name === 'Edit a note' && !state?.items.length)}>
          {s.name}<ArrowUpRight/></button>)}
    </div>
  </div>
}

function capacity(used: number | null, limit: number | null, ram = false) {
  if (used === null || !limit) return <span className="muted">Unavailable</span>
  const unit = ram ? ' MiB' : ''
  const quantity = (n: number) => ram ? String(+((n / 2**20).toFixed(1))) : String(n)
  return <div className="capacity">
    <span>{quantity(used)} <small>/ {quantity(limit)}{unit}</small></span>
    <div><i style={{width: Math.min(100, used * 100 / limit)+'%'}}/></div>
  </div>
}

function Process({record}: {record: Service}) {
  return <tr><td><b>{names[record.name] ?? record.name}</b>
    <small className="mono">{record.name}</small></td>
    <td><span className="status"><i className={record.status}/>{record.status}</span></td>
    <td>{capacity(record.ram,record.ramAssigned,true)}</td>
    <td>{capacity(record.caps,record.capsAssigned)}</td>
    <td className="mono">{record.version}</td>
  </tr>
}

function System({active}: {active: boolean}) {
  const {children} = useLive()
  const running = children?.filter(p => p.status === 'running').length
  return <div className="view" hidden={!active}>
    <header className="page-head"><h1>System</h1>
      <div className="host"><Cpu/>Genode <span>/</span> seL4</div>
    </header>
    {!children ? <p className="waiting">Waiting for the monitor…</p> : <>
      <div className="summary"><h2>Workspace processes</h2><span className="push">{running} of {children.length} running</span></div>
      <table>
        <thead><tr><th>Process</th><th>Status</th><th>Memory</th><th>Capabilities</th><th>Version</th></tr></thead>
        <tbody>{children.slice().sort((a,b) => Object.keys(names).indexOf(a.name)-Object.keys(names).indexOf(b.name))
          .map(p => <Process key={p.name} record={p}/>)}</tbody>
      </table>
      <p className="hint footnote"><Layers/>Latest usage and assigned quota from Sculpt. A restart changes the process version.</p>
    </>}
  </div>
}

function App() {
  const {children, state, notice, offer} = useLive()
  const [view, show] = useState<View>('Library')
  const running = children?.filter(p => clientNames.includes(p.name) && p.status === 'running').length
  const online = running === clientNames.length
  const title = useRef<HTMLElement>(null)
  useEffect(() => {
    genode.log('view ' + view)
    if (view !== 'Console') title.current?.focus()
  }, [view])
  useEffect(() => {
    function navigate(e: KeyboardEvent) {
      if (document.querySelector('dialog[open]') || e.ctrlKey || e.metaKey || e.altKey ||
          (e.target as HTMLElement).matches('input,textarea')) return
      if (['1','2','3'].includes(e.key)) {
        // The console focuses its input during keydown. Consume this key
        // before Blink can deliver its character to the new text field.
        e.preventDefault()
        show(navigation[Number(e.key)-1].title)
      }
    }
    window.addEventListener('keydown',navigate)
    return () => window.removeEventListener('keydown',navigate)
  }, [])
  return <>
    <aside>
      <div className="brand"><Mark/>Folio</div>
      <nav aria-label="Workspace">
        {navigation.map(({title, icon: Icon}, i) =>
          <button key={title} aria-current={view === title ? 'page' : undefined}
            aria-keyshortcuts={String(i+1)} title={title + '  ·  ' + (i+1)}
            onClick={() => show(title)}><Icon/>{title}
            {title === 'Library' && offer && view !== title &&
              <i className="incoming" aria-hidden="true" title="Browser page to review"/>}
          </button>)}
      </nav>
      <button className="health" onClick={() => show('System')} title="Inspect services">
        <i className={online ? 'running' : 'pending'}/>
        {running === undefined ? 'Connecting' : online ? 'Services online' : running + ' of ' + clientNames.length + ' online'}
      </button>
    </aside>
    <main tabIndex={-1} ref={title}>
      <Library active={view === 'Library'}/>
      <Console active={view === 'Console'}/>
      <System active={view === 'System'}/>
      <footer>
        <span role="status">{!state ? <CircleAlert/> : <CheckCircle2/>}
          {!state ? 'Waiting for the store' : notice?.revision === state.revision ? notice.text : 'Library connected'}
        </span>
        {state && <span className="push"><Bookmark/>{state.items.length} {state.items.length===1?'page':'pages'}
          <span className="rule"/><span>Revision {state.revision}</span></span>}
      </footer>
    </main>
  </>
}

const element = document.querySelector('#folio')!
connect(element)
const root = createRoot(element)
flushSync(() => root.render(<Provider store={store}><App/></Provider>))
genode.log('Folio mounted')
