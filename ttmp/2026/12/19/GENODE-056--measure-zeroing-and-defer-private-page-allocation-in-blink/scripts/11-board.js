const B = {type:'int',unit:'B'}
const ms = {type:'number',unit:'ms'}
const match=tap.type('paging.match',{doc:'GENODE-056. A pair of observations for the same window, checkpoint and launch epoch.',fields:{
 stage:'string',child:'string',epoch:'int',eager:B,paged:B,saved:B,touched:B,eagerLive:B,pagedLive:B,eagerRW:B,pagedRW:B,
 eagerMs:ms,pagedMs:ms,eagerInit:ms,pagedInit:ms}})
const costs=tap.type('paging.cost',{doc:'17-page guest control. Time in milliseconds for four successive phases.',fields:{
 core:'string',mode:'string',setup:ms,edge:ms,fill:ms,repeat:ms}})
const boot=tap.type('paging.boot',{doc:'Order check, sum of six application windows. Host counters cover the entire VM during the run from Relay to full.',fields:{trial:'string',charge:B,firstCleared:B,frontMs:ms,waitSeconds:'number',minor:'int',kvm:'int'}})
const phase=param.select('stage',['first','full','held','repeat'],{default:'full'})
const paired=tap.events(match).run('tables56')
const windows=paired.where((e,p)=>e.data.stage.eq(p.stage))
const start=paired.where(e=>e.data.stage.eq('first'))
dash('first-touch').title('Sculpt · The cost of a first touch').group('Genode').params(phase).view(ui.grid(
 ui.md('**Eager** gives each window RAM for the largest FFmpeg transform tables at load time. **Paged** keeps their addresses and supplies pages on first access. Both trials use the same instrumented base-hw core. First covers the six original launches. Full follows interaction. Held removes Tasks. Repeat includes its replacement.').title('01   When is a page needed?').span(3),
 ui.stat(windows.agg({n:e=>e.data.eager.sum()})).label('Eager · PD charge').unit('B').id('eager'),
 ui.stat(windows.agg({n:e=>e.data.paged.sum()})).label('Paged · PD charge').unit('B').id('paged'),
 ui.stat(windows.agg({n:e=>e.data.saved.sum()})).label('Difference · all windows').unit('B').id('saved'),
 ui.chart.bar(windows.select(e=>({view:e.data.child,eager:e.data.eager,paged:e.data.paged})).order('eager','desc')).x('view').y('eager','paged').unit('B').title('Whole process charge in Genode').span(3).id('charge'),
 ui.md('The first two columns count outstanding private grants. **RW** is the private writable load of Blink inside those grants. **Touched** counts physical table pages requested through the pager in bytes. A separate control forced faults at both ends. Zero means none of these table pages was requested.').title('02   Locate the difference').span(3),
 ui.table(windows.select(e=>({view:e.data.child,epoch:e.data.epoch,eager:e.data.eagerLive,paged:e.data.pagedLive,oldRW:e.data.eagerRW,newRW:e.data.pagedRW,touched:e.data.touched})).order('epoch','asc')).unit('eager','B').unit('paged','B').unit('oldRW','B').unit('newRW','B').unit('touched','B').title('Private backing and writable ELF data').span(3).id('grants'),
 ui.md('Fixed observations below. The core timer includes temporary mappings, zero stores, unmapping and scheduling waits. The frame interval includes serial tracing. These runs measure elapsed work and cannot establish a speedup.').title('03   Before the first frame').span(3),
 ui.table(start.select(e=>({view:e.data.child,clear_eager_ms:e.data.eagerMs,clear_paged_ms:e.data.pagedMs,frame_eager_ms:e.data.eagerInit,frame_paged_ms:e.data.pagedInit})).order('clear_eager_ms','desc')).title('Startup intervals · milliseconds').span(3).id('times'),
 ui.md('**probe56** logs every grant. **quiet56** uses the normal core. After setup the test touches both ends of an anonymous range, fills the remaining 15 pages and rereads all 17. Each phase has a separate timer. The lazy case reuses an existing pager thread.').title('04   What happens on a busy range?').span(3),
 ui.table(tap.events(costs).run('tables56').select(e=>({core:e.data.core,mode:e.data.mode,setup_ms:e.data.setup,edge_ms:e.data.edge,fill_ms:e.data.fill,reread_ms:e.data.repeat}))).title('Controlled anonymous range · milliseconds').span(3).id('cost'),
 ui.md('The second pair ran in reverse order on the same images with fresh overlays. **Charge** is the full desktop window total. Cleared bytes and elapsed milliseconds sum the six windows up to their own first presentations. Host delay, minor faults and KVM faults cover the VM from Relay launch to the full desktop. Host delay includes all QEMU threads.').title('05   Repeating the measurement').span(3),
 ui.table(tap.events(boot).run('recheck56').select(e=>({trial:e.data.trial,charge:e.data.charge,cleared:e.data.firstCleared,clear_ms:e.data.frontMs,wait_s:e.data.waitSeconds,minor:e.data.minor,KVM:e.data.kvm}))).unit('charge','B').unit('cleared','B').title('Run order · eager, paged, paged56r, eager56r').span(3).id('boots')
).cols(3)).register()
