const B={type:'int',unit:'B'}
const ms={type:'number',unit:'ms'}
const sample=tap.type('activity.sample',{doc:'Terminal 4 KiB translations in one self-scan. A includes writes. D counts dirty translations.',fields:{trial:'string',view:'string',epoch:'int',mode:'string',allP:'int',allA:'int',allD:'int',anonP:'int',anonA:'int',anonD:'int',rasterA:'int',rasterD:'int',calls:'int',walk:ms,elapsed:ms}})
const tile=tap.type('activity.tile',{doc:'Relay tiles inside 2 MiB leaves intersecting the paint buffer. Each tile covers sixteen pages.',fields:{base:'string',column:'int',mode:'string',p:'int',a:'int',d:'int'}})
const boot=tap.type('activity.boot',{doc:'One Fleet replay. Wall, CPU and wait use host samples bracketing the Monitor interval.',fields:{trial:'string',scans:'int',medianMs:ms,wall:'number',cpu:'number',wait:'number',output:B,charge:B,caps:'int'}})
const dense=tap.type('activity.dense',{doc:'Seventeen successive page writes on an ordinary base-hw kernel.',fields:{policy:'string',faults:'int',private:B,populate:ms,reread:ms}})
const phase=param.select('phase',['startup','interval'],{default:'interval'})
const data=tap.events(sample).run('pages57').where((e,p)=>e.data.mode.eq(p.phase))
const base=data.where(e=>e.data.trial.eq('access57'))
const tiles=tap.events(tile).run('pages57').where((e,p)=>e.data.mode.eq(p.phase))
dash('page-activity').title('Sculpt · Page activity').group('Genode').params(phase).view(ui.grid(
 ui.md('**Startup** reads the flags after presentation and clears them. **Interval** reads them four desktop pulses later, about one second. Present means a hardware translation exists. Accessed includes reads, instruction fetches and writes. Dirty records writes. Counts include shared code. Multiplying by 4 KiB gives a virtual footprint.').title('01   Which addresses did Blink use?').span(3),
 ui.table(base.select(e=>({view:e.data.view,epoch:e.data.epoch,present:e.data.allP,accessed:e.data.allA,dirty:e.data.allD,raster_A:e.data.rasterA,raster_D:e.data.rasterD,anon_A:e.data.anonA,anon_D:e.data.anonD})).order('epoch','asc')).title('Pages by launch · Tasks runs twice · A and D are subsets').span(3).id('pages'),
 ui.md('Relay’s 5,184,000-byte surface starts at **0x17c00000**. Each row spans 2 MiB. Move across 32 columns of 64 KiB each. Hover for the column index and the number of dirty pages out of 16. The final row includes addresses beyond the end of the surface.').title('02   Inside the paint buffer').span(3),
 ui.heat(tiles.select(e=>({base:e.data.base,column:e.data.column,dirty:e.data.d}))).x('column').y('base').v('dirty').title('Relay · dirty pages per tile').span(3).id('map'),
 ui.md('**base57** omits the observer. **off57** leaves it dormant. **access57** samples every view twice. **skip57** skips consecutive holes in the page table. Only Relay prints detail. **sparse57** runs pager controls with the ordinary core. CPU and scheduler delay cover all VM threads during the Monitor idle period.').title('03   Cost of observing the desktop').span(3),
 ui.table(tap.events(boot).run('pages57').select(e=>({build:e.data.trial,scans:e.data.scans,summary_ms:e.data.medianMs,output_B:e.data.output,wall_s:e.data.wall,cpu_s:e.data.cpu,wait_s:e.data.wait}))).title('Median summary time excludes detailed captures · zero means disabled').span(3).id('boot'),
 ui.table(data.where(e=>e.data.view.eq('relay')).select(e=>({build:e.data.trial,calls:e.data.calls,RPC_ms:e.data.walk,detail_ms:e.data.elapsed}))).title('Relay · scan and full capture').span(3).id('rpc'),
 ui.md('On a separate anonymous range, the guest writes one byte per page and then reads back every value. **Single** allocates one page per fault. **Grow** expands on adjacent writes. Both eventually store the same data. The timers exclude range setup.').title('04   Faults versus bytes').span(3),
 ui.table(tap.events(dense).run('pages57').select(e=>({policy:e.data.policy,faults:e.data.faults,bytes:e.data.private,write_ms:e.data.populate,reread_ms:e.data.reread}))).title('17 pages · two vCPUs').span(3).id('fault')
).cols(3)).register()
