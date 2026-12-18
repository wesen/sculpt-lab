import { useEffect, useRef, useState } from 'react'
import { Bookmark, Check, FileText, Globe2, Inbox, Plus, Search, Trash2, X } from 'lucide-react'
import { Landscape, tone } from './art'
import { cleanLink, cleanTitle, consumeOffer, services, useLive, type Item, type Offer } from './services'

function host(item: Item) {
  try {return new URL(item.url).hostname.replace(/^www\./, '')}
  catch {return 'Saved page'}
}

function Bookshelf() {
  return <section className="empty">
    <div className="illustration"><Landscape/></div>
    <h2>Keep a page for later</h2>
    <p>Save a link, add a note and pick up where you left off.<br/>Your library stays on this disk.</p>
  </section>
}

function OfferedAddress({url}: {url: string}) {
  const {origin, pathname} = new URL(url)
  return <>
    <div className="offered-address" dir="ltr">
      <Globe2/><div><strong>{origin}</strong><span className="mono" tabIndex={0}>{pathname}</span></div>
    </div>
    <small>Check the site and path. Query and fragment are omitted.</small>
  </>
}

// An open review owns the displayed snapshot. Later reports can only
// change the next Review button, never the address in this form.
type Modal = 'add' | 'remove' | Offer
export function Library({active}: {active: boolean}) {
  const {state, children, offer} = useLive()
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState('')
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [modal, setModal] = useState<Modal>()
  const review = typeof modal === 'object' ? modal : undefined
  const [error, fail] = useState('')
  const [change, {isLoading}] = services.useChangeMutation()
  const filter = useRef<HTMLInputElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const note = useRef<HTMLTextAreaElement>(null)
  const query = search.trim().toLowerCase()
  const all = state?.items ?? []
  const visible = all.filter(x => [x.title, x.url, x.note].some(s => s.toLowerCase().includes(query)))
  const item = visible.find(x => x.url === selected) ?? visible.at(-1)
  const hasDraft = item && drafts[item.url] !== undefined && drafts[item.url] !== item.note
  const live = !children || children.some(c => c.name === 'js_store' && c.status === 'running')
  const canChange = !!state && !isLoading && live
  const prompt = (kind: Modal) => {
    if (typeof kind === 'object') consumeOffer(kind)
    fail('')
    setModal(kind)
  }
  const dismiss = () => {
    if (isLoading) return
    dialog.current?.close()
    setModal(undefined)
    fail('')
  }
  const clearDraft = (url: string) => setDrafts(old => {
    const next = {...old}
    delete next[url]
    return next
  })

  useEffect(() => {
    if (modal) {
      dialog.current?.showModal()
      dialog.current?.querySelector('input')?.focus()
    }
  }, [modal])
  useEffect(() => {
    if (!active) return
    const onKey = (e: KeyboardEvent) => {
      if (modal || e.ctrlKey || e.altKey || e.metaKey ||
          (e.target as HTMLElement).matches('input,textarea')) return
      if (e.key === '/') { e.preventDefault(); filter.current?.focus() }
      if (e.key.toLowerCase() === 'n' && canChange) {e.preventDefault(); prompt('add')}
      if (e.key.toLowerCase() === 'r' && offer && !isLoading) {e.preventDefault(); prompt(offer)}
      if (e.key.toLowerCase() === 'e') {e.preventDefault(); note.current?.focus()}
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [active, canChange, isLoading, modal, offer])

  async function saveNote() {
    if (!item || !hasDraft || !canChange) return
    fail('')
    const result = await change({action: 'edit', url: item.url, note: drafts[item.url]})
    if (result.error) fail(String(result.error))
    else clearDraft(item.url)
  }
  async function confirm(form: HTMLFormElement) {
    if (!canChange) return
    fail('')
    if (modal === 'remove' && item) {
      const result = await change({action: 'remove', url: item.url})
      if (result.error) return fail(String(result.error))
      clearDraft(item.url)
    } else if (modal === 'add' || review) {
      const values = new FormData(form)
      let url: string
      try { url = review?.url ?? cleanLink(String(values.get('url'))) }
      catch {return fail('Use a public http:// or https:// address without credentials.')}
      if (all.some(x => x.url === url)) return fail('This page is already in your library.')
      const title = cleanTitle(String(values.get('title'))) || new URL(url).hostname
      const result = await change({action: 'save', url, title, note: String(values.get('note'))})
      if (result.error) return fail(String(result.error))
      setSearch('')
      setSelected(url)
    }
    dismiss()
  }

  return <div className="view" hidden={!active}>
    <header className="page-head">
      <h1>Library</h1>
      <div className="library-actions">
        {offer && !review && <button className="review" aria-label="Review" aria-describedby="offer-site"
            title="Review browser page  ·  R" aria-keyshortcuts="r"
            disabled={isLoading} onClick={() => prompt(offer)}>
          <Inbox/>Review <span id="offer-site">{new URL(offer.url).host}</span><kbd>R</kbd>
        </button>}
        <button className="primary" disabled={!canChange} onClick={() => prompt('add')}>
          <Plus/> Add page</button>
      </div>
    </header>
    {!live && <p className="issue" role="status">The store is offline. Your drafts are still here.</p>}
    {!state ? <p className="waiting">Connecting to your library…</p> :
      !all.length ? <Bookshelf/> :
      <div className="split">
        <section className="collection" aria-label="Saved pages">
          <label className="search"><Search/>
            <input ref={filter} type="text" aria-label="Search library" value={search}
              onChange={e => setSearch(e.target.value)} placeholder="Search pages" onKeyDown={e => {
                if (e.key === 'Escape') {setSearch(''); e.currentTarget.blur()}
              }}/>
            {search ? <button className="icon" aria-label="Clear search" onClick={() => setSearch('')}><X/></button> : <kbd>/</kbd>}
          </label>
          <div className="column-name">{query ? 'Results' : 'Saved pages'} <span>{visible.length}</span></div>
          <div className="items">
          {visible.slice().reverse().map(page => {
            const domain = host(page)
            const [bg, , , , fg] = tone(domain)
            return <button key={page.url} className="reading" aria-pressed={page === item}
                onClick={() => {setSelected(page.url); fail('')}}>
              <span className="monogram" style={{background: bg, color: fg}}>{domain[0].toUpperCase()}</span>
              <span className="name"><b>{page.title}</b><small>{domain}</small></span>
              {drafts[page.url] !== undefined && drafts[page.url] !== page.note &&
                <i aria-label="Unsaved note" title="Unsaved note"/>}
            </button>
          })}
          </div>
        </section>
        {item ? <article className="detail">
          <Landscape palette={tone(host(item))}/>
          <div className="origin">
            <Globe2/><span>{host(item)}</span>
            <button className="icon push" aria-label="Remove page" title="Remove page"
               disabled={!canChange} onClick={() => prompt('remove')}><Trash2/></button>
          </div>
          <h2 title={item.title}>{item.title}</h2>
          <p className="address" title={item.url}>{item.url}</p>
          <label className="note-label" htmlFor="note"><FileText/> Notes</label>
          <textarea id="note" ref={note} placeholder="Write a note…" spellCheck={false}
            value={drafts[item.url] ?? item.note} readOnly={isLoading}
            onChange={event => setDrafts({...drafts, [item.url]:event.target.value})}/>
          <div className="action-row">
            {hasDraft ? <button className="quiet" disabled={isLoading} onClick={() => {clearDraft(item.url); fail("")}}>Discard</button>
              : <span className="hint"><Check/> Saved on disk</span>}
            <button className="primary push" disabled={!hasDraft || !canChange}
              onClick={saveNote}>{isLoading && !modal ? 'Saving…' : 'Save note'}</button>
          </div>
          {error && !modal && <span className="issue" role="alert">{error}</span>}
        </article> : <div className="nothing"><Search/><h2>No pages found</h2><p>Try another title, address or note.</p>
           <button className="quiet" onClick={() => setSearch('')}>Clear search</button></div>}
      </div>}
    <dialog ref={dialog} onCancel={e => {e.preventDefault(); dismiss()}} aria-labelledby="dialog-label">
      {modal && <form onSubmit={e => {e.preventDefault(); void confirm(e.currentTarget)}}>
        <div className="action-row">
          <h2 id="dialog-label">{review ? 'Review browser page' : modal === 'add' ? 'Add a page' : 'Remove this page?'}</h2>
          <button type="button" aria-label="Close" className="icon push" onClick={dismiss} disabled={isLoading}><X/></button>
        </div>
        {modal !== 'remove' ? <>
          {review ? <OfferedAddress url={review.url}/> : <>
            <label>Web address<input name="url" type="text" required placeholder="https://example.org"
              readOnly={isLoading} autoComplete="off" spellCheck={false}/></label>
            <small>Only the site and path are saved. Query and fragment are omitted.</small>
          </>}
          <label>Title<input name="title" defaultValue={review?.title} autoComplete="off"
            placeholder="Use the site name" readOnly={isLoading} onKeyDown={e => {
              if (review && e.key === 'Enter') {
                e.preventDefault()
                dialog.current?.querySelector('textarea')?.focus()
              }
            }}/></label>
          <label>Notes<textarea name="note" placeholder="What would you like to remember?"
            readOnly={isLoading} spellCheck={false}/></label>
        </> : <p>“{item?.title}” and its note will be removed from your library.</p>}
        {!live && <p role="status" className="issue">The store is offline. Keep this window open to save later.</p>}
        {live && !state && <p role="status" className="waiting">Waiting for the store…</p>}
        {error && <p role="alert" className="issue">{error}</p>}
        <div className="action-row end">
          <button type="button" className="quiet" onClick={dismiss} disabled={isLoading}>Cancel</button>
          <button type="submit" disabled={!canChange} className={modal === 'remove' ? 'danger' : 'primary'}>
            {modal === 'remove' ? 'Remove' : <><Bookmark/>{isLoading ? 'Saving…' : 'Save page'}</>}</button>
        </div>
      </form>}
    </dialog>
  </div>
}
