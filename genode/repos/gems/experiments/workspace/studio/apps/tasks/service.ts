import type {Database} from '../../api'
export default function tasks({query}:Database){
  const size=()=>query<number>('SELECT count(*) FROM tasks')
  const thisService={
    methods:{
      size,
      summary:async()=>JSON.stringify(await query("SELECT json_object('total',count(*),'done',coalesce(sum(done),0)) FROM tasks")),
      async toggle(id:number){await thisService.actions.toggle({id});return id},
      async add(title:string){await thisService.actions.add({title});return size()}
    },
    snapshot:()=>query(`SELECT json_group_array(json_object('id',id,'title',title,'done',done))
      FROM (SELECT * FROM tasks ORDER BY done,id DESC)`),
    actions:{
      async add({title}:{title:string}){
        if(typeof title!=='string'||!title.trim()||title.length>120)throw Error('invalid task')
        // The worst escaped UTF-16 unit takes six JSON bytes. Reserve half a Report for the view.
        await query(`INSERT INTO tasks(title) SELECT json_extract(?1,'$.title')
          WHERE (SELECT count(*) FROM tasks)<40 RETURNING id`,{title:title.trim()})
          .then(id=>{if(!id)throw Error('board full')})
      },
      async toggle({id}:{id:number}){
        if(!Number.isSafeInteger(id))throw Error('invalid id')
        const match=await query("UPDATE tasks SET done=1-done WHERE id=json_extract(?1,'$.id') RETURNING id",{id})
        if(!match)throw Error('missing task')
      }
    }
  }
  return thisService
}
