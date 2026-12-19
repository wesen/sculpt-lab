// The private operator is the only provisioner. Fleet also checks the caller of run.
interface ProviderGrant {lunaroute?: string, bling?: string, fixture?: boolean}
interface Transport {transport(data: unknown): Promise<{ok?:boolean}>}
export default function vault(api:Transport){
  let grant:ProviderGrant|undefined
  let attached=false
  async function lock(){
    grant=undefined
    attached=false
    await api.transport({op:'lock'})
    return true
  }
  return {methods:{
    async provision(raw:string){
      const source=JSON.parse(raw)
      const next:ProviderGrant={}
      if(source.fixture===true)next.fixture=true
      else for(const name of ['lunaroute','bling'] as const){
        const key=source[name]
        if(typeof key==='string'&&key.trim())next[name]=key
      }
      if(!Object.keys(next).length)throw Error('no model access')
      if(grant)await lock()
      grant=next
      return true
    },
    lock,
    status:()=>JSON.stringify({providers:Object.keys(grant||{}),attached}),
    async run(raw:string){
      if(!grant)throw Error('model vault locked')
      const r=JSON.parse(raw)
      if(!['limits','open','send','poll','result','cancel','fragment','next'].includes(r.op))
        throw Error('model operation')
      if(!attached){
        if(!grant.fixture&&!(await api.transport({op:'authorize',credentials:grant}))?.ok)
          throw Error('model link failed')
        attached=true
      }
      return JSON.stringify(await api.transport(r))
    }
  }}
}
