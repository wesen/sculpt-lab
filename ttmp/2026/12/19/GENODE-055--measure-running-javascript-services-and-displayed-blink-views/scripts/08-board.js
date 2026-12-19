const B={type:'int',unit:'B'}
const memory={phase:'string',pd:B,used:B,total:B,physical:B,external:B,native:B,executable:B}
const identity={event_id:'int',us:'int',child:'string',app:'string',epoch:'int',contexts:'int',heap_limit:B}
const first=tap.type('heap.first',{doc:'Main-world isolate immediately after first framebuffer refresh',fields:{...memory,...identity}})
const current=tap.type('heap.live',{doc:'Last periodic observation in the named idle interval, restricted to the active epoch after readiness',fields:{...memory,...identity,checkpoint:'string',age_us:'int',observations:'int',min_used:B,max_used:B,parent:B}})
const summed=tap.type('heap.sum',{doc:'Sum of the latest ready observations by process role',fields:{...memory,checkpoint:'string',children:'int'}})
const detail=tap.type('heap.native',{doc:'Window backing estimate in the separate native55 control at full',fields:{child:'string',pd:B,live:B,used:B,allocated:B,elf:B,raster:B,partition:B,code:B,anon:B,allocator:B,remainder:B}})
const trial=param.select('trial',['apps55','view55','native55'],{default:'apps55'})
const checkpoint=param.select('checkpoint',['full','held','repeat'],{default:'full'})
const js=tap.events(current).run(trial).where((e,p)=>e.data.checkpoint.eq(p.checkpoint))
const roles=tap.events(summed).run(trial).where((e,p)=>e.data.checkpoint.eq(p.checkpoint))
const views=roles.where(e=>e.data.phase.eq('window'))
const native=tap.events(detail).run('native55')
dash('running-heaps').title('Sculpt · Running JavaScript').group('Genode').params(trial,checkpoint).view(ui.grid(
 ui.md('**apps55** runs the eight services with Genode slabs and the six windows with jemalloc. **view55** also gives the windows slabs. **native55** adds allocator and core probes to the first configuration. Full is the loaded desktop. Held removes Tasks. Repeat restarts it.').title('01   Which processes are running?').span(3),
 ui.stat(roles.where(e=>e.data.phase.eq('worker')).select(e=>({n:e.data.used}))).label('Services · used V8 heap').unit('B').id('services'),
 ui.stat(views.select(e=>({n:e.data.used}))).label('Windows · used V8 heap').unit('B').id('windows'),
 ui.stat(views.select(e=>({n:e.data.pd}))).label('Windows · whole PD charge').unit('B').id('charge'),
 ui.chart.bar(js.select(e=>({child:e.data.child,used:e.data.used,capacity:e.data.total})).order('used','desc')).x('child').y('used','capacity').unit('B').title('Heap in use and total V8 heap · each process').span(3).id('bars'),
 ui.md('A name ending in **_ui** identifies a separate Blink process. A worker must finish startup. A window must also refresh and pass any application-ready marker. Used can include garbage awaiting collection. The physical column is V8’s own counter. External storage is accounted separately by V8. These counters overlap the process charge.').title('02   What do these bytes mean?').span(3),
 ui.table(js.select(e=>({process:e.data.child,epoch:e.data.epoch,contexts:e.data.contexts,used:e.data.used,total:e.data.total,physical:e.data.physical,external:e.data.external,PD:e.data.pd})).order('PD','desc')).unit('used','B').unit('total','B').unit('physical','B').unit('external','B').unit('PD','B').title('Last sample inside the selected idle interval').span(3).id('values'),
 ui.table(js.select(e=>({process:e.data.child,count:e.data.observations,age_us:e.data.age_us,minimum:e.data.min_used,maximum:e.data.max_used,executable:e.data.executable,malloced:e.data.native})).order('age_us','asc')).unit('minimum','B').unit('maximum','B').unit('executable','B').unit('malloced','B').title('Sample age at checkpoint · range of observations · V8 details').span(3).id('age'),
 ui.md('The first refresh may precede the application loading its data. Compare these initial observations with the periodic readings above. Tasks has two instances separated by a shutdown. This table covers the whole selected run.').title('03   First frame versus application state').span(3),
 ui.table(tap.events(first).run(trial).select(e=>({view:e.data.child,epoch:e.data.epoch,JS:e.data.used,heap:e.data.total,external:e.data.external,PD:e.data.pd})).order('epoch','asc')).unit('JS','B').unit('heap','B').unit('external','B').unit('PD','B').title('After framebuffer refresh · all launches').span(3).id('first'),
 ui.md('Fixed reference below · **native55 at full**. The six views charged 311.30 MiB. Used JS accounted for 18.15 MiB inside that charge. The following table groups storage by where it came from. Some of the JS heap lives in that storage. Never add the JS figure again.').title('04   What else does Blink allocate?').span(3),
 ui.table(native.select(e=>({window:e.data.child,ELF:e.data.elf,jemalloc:e.data.allocator,pool:e.data.partition,mmap:e.data.anon,raster:e.data.raster,code:e.data.code,other:e.data.remainder})).order('jemalloc','desc')).unit('ELF','B').unit('jemalloc','B').unit('pool','B').unit('mmap','B').unit('raster','B').unit('code','B').unit('other','B').title('Estimated backing · writable loads, allocators and surfaces').span(3).id('backing'),
 ui.md('ELF covers the writable program and library segments. Pool counts backed PartitionAlloc chunks. mmap counts direct anonymous mappings, including engine storage. Raster is the private pixel buffer. Code is sparse code backing. Other includes unclassified grants and reporting differences. jemalloc includes mapped and retained capacity.').span(3),
 ui.chart.bar(native.select(e=>({view:e.data.child,capacity:e.data.allocator,allocated:e.data.allocated}))).x('view').y('capacity','allocated').unit('B').title('jemalloc · capacity and bytes allocated to callers').span(3).id('allocator'),
 ui.table(tap.events(summed).where(e=>e.data.phase.eq('window')).select(e=>({run:e.run,stage:e.data.checkpoint,views:e.data.children,used:e.data.used,total:e.data.total,PD:e.data.pd}))).unit('used','B').unit('total','B').unit('PD','B').title('All trials · compare at matching window counts').span(3).id('runs')
).cols(3)).register()
