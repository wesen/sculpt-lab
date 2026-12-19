// A run contains one full base-hw desktop replay. Window panels follow the
// instance present in the full report. The Tasks relaunch has its own epoch.
const mb = { type: 'number', unit: 'MiB' }
const bytes = { type: 'int', unit: 'B' }
const windowName = ['string', 'Fleet application name in the full desktop report']
const host = tap.type('host.mem', {
  doc: 'Linux smaps for the QEMU process and guest RAM memfd, sampled on the recorder clock.',
  fields: { elapsed_s: 'number', qemu: mb, guest_memfd: mb }
})
const report = tap.type('fleet.report', {
  doc: 'One complete nested init report. Host RSS covers the entire QEMU process.',
  fields: { label: 'string', step: 'int', seconds: 'number', fleet: mb, workers: mb, windows: mb, rss: mb }
})
const phase = tap.type('window.phase', {
  doc: 'Guest PD charge and cumulative successful mapping requests at a startup checkpoint.',
  fields: { app: windowName, stage: 'string', step: 'int', pd: mb, anon: mb, file: mb, caps: 'int' }
})
const windowSample = tap.type('window.sample', {
  doc: 'One row per Blink instance at full desktop. Engine and PA observations are from the first frame.',
  fields: { app: windowName, epoch: 'int', pd: mb, caps: 'int', js: mb, cpp: mb, pa: mb, raster: mb }
})
const request = tap.type('window.request', {
  doc: 'One successful direct mmap request through first presentation. A site names the requesting subsystem above the mapping function.',
  fields: { app: windowName, site: 'string', kind: 'string', bytes, mib: mb, path: 'string' }
})
const caller = tap.type('window.caller', {
  doc: 'Successful requests by object group through first presentation. Volumes include later releases.',
  fields: { app: windowName, owner: 'string', anon: mb, file: mb, largest: mb }
})
const run = param.select('run', ['half51','stack51'], { default: 'half51' })
const app = param.select('app', ['relay','desktop_notes','tasks','files','notebook','monitor'], {default:'relay'})
const reports = tap.events(report).run(run)
const phases = tap.events(phase).run(run).where((e,p) => e.data.app.eq(p.app))
const windows = tap.events(windowSample).run(run)
const selected = windows.where((e,p) => e.data.app.eq(p.app))
const maps = tap.events(request).run(run).where((e,p) => e.data.app.eq(p.app))
const direct = tap.events(caller).run(run).where((e,p) => e.data.app.eq(p.app))

dash('sculpt-memory').title('Sculpt · Window memory').group('Genode')
  .params(run, app)
  .view(ui.grid(
    ui.md('Choose an app and a recording. Both boots opened the same six apps. **stack51** reserved 64 MiB for V8 code in each process. **half51** capped it at 32 MiB. This changed the capacity. The separate Executable memory board tests keeping all 64 MiB.').title('01   What does a window cost?').span(3),
    ui.stat(reports.where(e => e.data.label.eq('full')).select(e => ({v:e.data.fleet})))
      .label('Fleet at full desktop').unit('MiB').id('fleet'),
    ui.stat(selected.select(e => ({v:e.data.pd}))).label('Selected window · PD').unit('MiB').id('pd'),
    ui.stat(selected.select(e => ({v:e.data.js}))).label('V8 used · first frame').unit('MiB').id('js'),
    ui.md('Fleet adds its application windows and JavaScript workers. The selected window is already inside that number. PD is the RAM Genode charges to that process. The V8 heap shows JavaScript objects at first paint. These measurements overlap. One MiB is 1,048,576 bytes.').title('Reading the totals').span(3),
    ui.table(tap.events(windowSample).where((e,p) => e.data.app.eq(p.app))
      .select(e=>({run:e.run, window:e.data.app, pd:e.data.pd, js:e.data.js, cpp:e.data.cpp,
        pool:e.data.pa, raster:e.data.raster})).order('run','desc'))
      .title('Selected window across runs · PD at full desktop · engine and buffer observations in MiB').id('comparison').span(2),
    ui.table(tap.events(request).where((e,p)=>e.data.app.eq(p.app)).where(e=>e.data.site.eq('V8 code range'))
      .select(e=>({run:e.run, code_mib:e.data.mib})).order('run','desc'))
      .title('V8 code range by run · MiB').id('code').span(1),
    ui.md('QEMU is the host process running the entire desktop. Its RSS counts resident host pages. The memfd line tracks the guest RAM portion. The x-axis names the latest action. The bars add all running children of each kind. At held, Tasks is stopped. Its Genode account disappears while Linux can keep those pages resident for reuse.').title('02   Inside the guest and outside it').span(3),
    ui.chart.line(tap.events(host).run(run)
        .select(e => ({seconds:e.data.elapsed_s, QEMU:e.data.qemu, memfd:e.data.guest_memfd})).order('seconds','asc'))
      .x('seconds').y('QEMU','memfd').unit('MiB').title('Resident RAM · seconds from recorder start').id('residency').span(3),
    ui.chart.bar(reports.select(e => ({step:e.data.step, checkpoint:e.data.label, windows:e.data.windows,
        workers:e.data.workers})).order('step','asc'))
      .x('checkpoint').y('windows','workers').unit('MiB').title('Totals after each action · blue = all windows · orange = all workers').id('children').span(2),
    ui.chart.bar(phases.select(e => ({step:e.data.step, stage:e.data.stage, pd:e.data.pd})).order('step','asc'))
      .x('stage').y('pd').unit('MiB').title('Selected window · PD at startup').id('startup'),
    ui.md('Epoch identifies a launch. Caps count handles to Genode objects. JS and C++ are heap readings. PA is backing for the native Chromium data pool. Raster is one pixel buffer. All are partial views of the same process. Look at the jump from HTML to platform during startup.').title('03   How to read a window').span(3),
    ui.table(windows.select(e => ({window:e.data.app,epoch:e.data.epoch,pd:e.data.pd,caps:e.data.caps,
      js:e.data.js,cpp:e.data.cpp,pa:e.data.pa,raster:e.data.raster})).order('pd','desc'))
      .title('Full PD and first frame observations · MiB · overlapping measures').id('windows').span(2),
    ui.table(direct.select(e => ({object:e.data.owner,anon:e.data.anon,file:e.data.file,largest:e.data.largest})).order('anon','desc'))
      .title('Direct mmap callers · MiB').id('callers'),
    ui.md('A site describes the request higher in the call stack. The direct caller is the object that invoked mmap. Anonymous requests have no file. Each request counts once even if later freed. The leading ellipsis marks a truncated outer stack.').title('04   Who asked for the memory?').span(3),
    ui.table(maps.groupBy(e => ({site:e.data.site,kind:e.data.kind})).agg({
        calls:x.count(), bytes:e=>e.data.bytes.sum(), largest:e=>e.data.bytes.max()}).order('bytes','desc'))
      .title('Mapping requests by site through frame 1 · bytes').id('sites').span(2),
    ui.table(phases.select(e=>({step:e.data.step,stage:e.data.stage,pd:e.data.pd,anon:e.data.anon,file:e.data.file,caps:e.data.caps})).order('step','asc'))
      .title('PD and cumulative requests · MiB').id('phases'),
    ui.table(reports.select(e => ({step:e.data.step,checkpoint:e.data.label,seconds:e.data.seconds,
        fleet:e.data.fleet,qemu:e.data.rss})).order('step','asc'))
      .title('Guest charge and QEMU RSS · MiB').id('rss'),
    ui.table(maps.select(e=>({mib:e.data.mib,kind:e.data.kind,path:e.data.path})).order('mib','desc'))
      .title('Mapped by · outer call to inner call').id('paths').span(2)
  ).cols(3))
  .doc({summary:'Select a Fleet window. Compare protection-domain charges, first-frame engine readings and cumulative mmap requests. The scopes overlap. QEMU RSS includes guest memory retained by the host.'})
  .register()
