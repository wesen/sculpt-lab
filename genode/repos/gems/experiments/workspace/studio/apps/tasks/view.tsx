import type {Props} from '../../api'
type Task={id:number,title:string,done:number}
export default function Tasks({state,act,busy}:Props<Task[]>){
  return <section>
    <div className="summary"><h1>My tasks</h1><span>{state.filter(t=>t.done).length} of {state.length} done</span></div>
    <form onSubmit={async e=>{
      e.preventDefault()
      const input=e.currentTarget.elements.namedItem('title') as HTMLInputElement
      if(await act('add',{title:input.value}))input.value=''
    }}>
      <input name="title" placeholder="What needs doing?" aria-label="Task title" maxLength={120} required/>
      <button disabled={busy}>Add task</button>
    </form>
    {state.length===0&&<p>Add your first task above.</p>}
    {state.map(t=><button className="task" key={t.id} aria-pressed={!!t.done} disabled={busy}
      onClick={()=>act('toggle',{id:t.id})}>
      <span>{t.done?'✓':''}</span>{t.title}
    </button>)}
  </section>
}
