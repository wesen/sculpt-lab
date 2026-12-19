const calls=tap.type('flame.call',{doc:'One successful request through first presentation. The first six graphical launches are included once each.',fields:{app:'string',origin:'string',site:'string',size:{type:'int',unit:'B'},cut:'int',depth:'int',located:'int',leaf:'string',file:'string'}})
const app=param.select('app',['relay','desktop_notes','files','monitor','notebook','tasks'],{default:'relay'})
const detail=param.select('detail',['deep52','flame52'],{default:'deep52'})
const all=tap.events(calls).run(detail)
const selected=all.where((e,p)=>e.data.app.eq(p.app))
const volume=kind=>selected.where(e=>e.data.origin.eq(kind)).agg({v:e=>e.data.at('size').sum()})
dash('allocation-stacks').title('Sculpt · Allocation call sites').group('Genode').params(app,detail).view(ui.grid(
 ui.md('**deep52** traces up to 126 addresses per request. **flame52** is the initial 18-address run. Both capture successful requests until each app paints its first frame. Pick a window above. Anonymous mappings use Genode libc, which allocates and zeroes RAM. File mappings request resources such as fonts. Some mappings have already been released by the time you see the desktop.').title('01   What did this window request?').span(3),
 ui.stat(volume('Anonymous mmap')).unit('B').label('libc · anonymous').id('anon'),
 ui.stat(volume('File mmap')).unit('B').label('libc · file mappings').id('files'),
 ui.stat(volume('Private raster')).unit('B').label('Native · private pixel buffer').id('bitmap'),
 ui.md('Native requests sample new PartitionAlloc backing, sparse code commitments and one private paint buffer. A pool chunk is assigned to the call that first needed it. Later objects can reuse that chunk. The GUI server allocates its own surface.').title('02   Which subsystem asked?').span(3),
 ui.chart.bar(selected.groupBy(e=>({site:e.data.site})).agg({bytes:e=>e.data.at('size').sum()}).order('bytes','desc')).x('site').y('bytes').unit('B').title('Requested bytes by site').id('rank').span(3),
 ui.table(selected.groupBy(e=>({origin:e.data.origin,site:e.data.site,location:e.data.file})).agg({requests:x.count(),bytes:e=>e.data.at('size').sum()}).order('bytes','desc')).unit('bytes','B').title('Nearest resolved source line · diagnostic build').id('sites').span(3),
 ui.md('Open the interactive flame graph on the lab computer at `http://127.0.0.1:8749/?view=allocations&run=deep52&app=relay#flame`. Choose the same window in Applications. Change deep52 to flame52 in the URL for the earlier run. Width is the sum of request sizes. Read upward from callers to callees. Click a frame to zoom. Hover or focus to see the resolved source.').title('03   How do I follow a call?').span(3),
 ui.table(selected.groupBy(e=>({function_name:e.data.leaf,location:e.data.file})).agg({calls:x.count(),bytes:e=>e.data.at('size').sum()}).order('bytes','desc')).unit('bytes','B').title('Innermost frame with a location').id('frames').span(3),
 ui.md('The last two panels cover all six windows. Depth-limited calls lost outer callers. Located frames include inline functions from selected debug objects. The counts below describe trace coverage. Use the Executable memory board to see RAM charges.').title('04   How much of the stack did we see?').span(3),
 ui.heat(all.groupBy(e=>({window:e.data.app,route:e.data.origin})).agg({bytes:e=>e.data.at('size').sum()})).x('window').y('route').v('bytes').unit('B').title('Request volume · all apps').id('heat').span(3),
 ui.table(all.groupBy(e=>({window:e.data.app})).agg({requests:x.count(),limited:e=>e.data.cut.sum(),frames:e=>e.data.depth.sum(),located:e=>e.data.located.sum()})).title('Unwinding and line coverage').id('coverage').span(3)
).cols(3)).register()
