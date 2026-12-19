// Use the original tool execution and chat-mode checks.
;(() => {
  const register=(name,writes,description,properties,request)=>{
    const spec={name,writes,description,inputSchema:{type:'object',properties,required:Object.keys(properties),additionalProperties:false}}
    RC.TOOL_SPECS.push(spec)
    RC.TOOL_BY_NAME[name]=spec
    TOOLS[name]=async(_run,input)=>{
      const value=await window.relayCall('desktop',request(input))
      return {output:JSON.stringify(value)}
    }
  }
  register('inspect_desktop',false,'Read a running Sculpt service. Tasks and notebook return totals, documents lists guest Documents, monitor reports component resource use and broker calls.',
    {source:{type:'string',enum:['tasks','notebook','documents','monitor']}},
    ({source})=>{
      if(!['tasks','notebook','documents','monitor'].includes(source))throw Error('unknown source')
      return {source}
    })
  register('propose_dashboard',true,'Submit a new monitoring dashboard for human review in Atlas. It can read Monitor only. The operator chooses whether to install it.',
    {title:{type:'string',maxLength:48},metrics:{type:'array',items:{type:'string',enum:['memory','capabilities','calls']}}},
    ({title,metrics})=>({source:'dashboard',title,metrics}))
})()
