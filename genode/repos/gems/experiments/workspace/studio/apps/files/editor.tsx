import type {Props} from '../../api'
import {documents,editable,type Edit,type Shared} from './shared'
declare const React:typeof import('react')

export function Editor({state:s,act,busy}:Pick<Props<Shared>,'state'|'act'|'busy'>){
  const [draft,set]=React.useState<Edit>()
  const edit=draft??{name:s.name,body:s.body??'',expected:s.body}
  const bytes=new TextEncoder().encode(edit.body).length
  const fresh=s.body===null, conflict=draft&&draft.expected!==s.body
  const valid=editable(edit.name)&&bytes<=2048&&!edit.body.includes('\0')
  return <section>
    <div className="line">
      <h1>Shared document</h1>
      <button className="quiet" disabled={busy} onClick={()=>act('closefile')}>{draft?'Discard & close':'Close'}</button>
    </div>
    <div className="line">
      <code>{documents}/</code>
      {fresh?<input aria-label="File name" placeholder="Notes.md" value={edit.name} maxLength={128}
        disabled={busy} onChange={e=>set({...edit,name:e.target.value})}/>:<b style={{overflowWrap:'anywhere'}}>{s.name}</b>}
    </div>
    <textarea aria-label="Shared text" value={edit.body} readOnly={busy} onChange={e=>set({...edit,body:e.target.value})}
      placeholder="Write plain text or Markdown…" spellCheck={false}
      style={{display:'block',width:'100%',height:'38vh',resize:'none',padding:'18px',margin:'16px 0',border:'1px solid #d4ddd7',
        borderRadius:8,color:'inherit',font:'16px/1.6 monospace',background:'#f7f9f6'}}/>
    <div className="line hint">
      <span>{bytes.toLocaleString()} / 2,048 bytes · {draft?'Unsaved':fresh?'New file':'Saved'}</span>
      {!fresh&&<button className="quiet" disabled={busy} onClick={()=>act('reloadfile')}>{draft?'Discard & reload':'Reload'}</button>}
      <button disabled={busy||!draft||!valid} onClick={()=>act('savefile',edit)}>{fresh?'Create':'Save'}</button>
    </div>
    <p className="hint" role="status">{conflict?'The file changed. Copy your draft before reloading.':
      s.error?'Could not complete operation · '+s.error:
      fresh?'Start with a letter or digit. Use a .txt or .md extension.':'Shared with Files and Notebook · manual save'}</p>
  </section>
}
