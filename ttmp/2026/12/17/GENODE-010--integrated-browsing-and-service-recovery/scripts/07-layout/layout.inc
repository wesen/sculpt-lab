// Private diagnostics. The fixed script returns only aggregate counts,
// rounded CSS pixels and enumerations. No HTML, input text or identifiers.
#include "content/public/browser/render_frame_host.h"
#include "content/public/browser/web_contents.h"
#include "content/public/common/isolated_world_ids.h"

namespace {
constexpr char16_t kLayoutSnapshot[] = uR"STATS((() => {
  const root = document.documentElement
  const selectors = ['body', '#nav-belt', '#twotabsearchtextbox',
    '#nav-search-submit-button', '#nav-link-accountList',
    '[data-component-type="s-search-result"]', '#firstHeading', '.mw-body-content',
    'main', 'h1', '#ping', '#result', '#number', '#binding']
  const images = [...document.images]
  const visible = images.filter(el => {
    const r = el.getBoundingClientRect()
    return r.width > 0 && r.height > 0 && r.bottom > 0 && r.right > 0 &&
      r.top < innerHeight && r.left < innerWidth
  })
  const stats = list => [list.length, list.filter(i => i.complete && i.naturalWidth).length,
                         list.filter(i => i.complete && !i.naturalWidth).length]
  const records = [
    [0, innerWidth, innerHeight, root.clientWidth, root.scrollWidth, root.scrollHeight,
     ['loading','interactive','complete'].indexOf(document.readyState),
     document.scripts.length, document.styleSheets.length, +(document.fonts.status === 'loaded'),
     document.querySelectorAll(selectors[5]).length],
    [1, ...stats(images), ...stats(visible)]
  ]
  const ctx = document.createElement('canvas').getContext('2d')
  const widths = ['Arial, sans-serif', 'sans-serif', 'serif', 'monospace'].map(family => {
    if (!ctx) return -1
    ctx.font = '14px ' + family
    return Math.round(ctx.measureText('Account & Lists').width)
  })
  records.push([2, ...widths])
  selectors.forEach((sel, index) => {
    const item = document.querySelector(sel)
    if (!item) return
    const {x,y,width,height} = item.getBoundingClientRect()
    const style = getComputedStyle(item)
    const display = ['none','block','inline','inline-block','flex','grid'].indexOf(style.display)
    const font = ['Arial, sans-serif','sans-serif','serif','monospace'].indexOf(style.fontFamily)
    records.push([3 + index, ...[x,y,width,height,parseFloat(style.fontSize)].map(Math.round),
                  display, font])
  })
  return records
})())STATS";

// Rows 0..2 describe viewport/document, images and widths. Rows 3..16
// correspond to the 14 fixed selectors. A missing selector has no row.
void ReportLayout(unsigned sequence, base::Value reply) {
  const auto* rows = reply.GetIfList();
  if (!rows || rows->size() < 3 || rows->size() > 17) {
    std::fprintf(stderr, "layout %u unavailable\n", sequence);
    return;
  }
  for (const auto& row : *rows) {
    const auto* fields = row.GetIfList();
    if (!fields || fields->empty())
      return;
    const int id = (*fields)[0].GetIfInt().value_or(-1);
    const size_t width = id == 0 ? 11 : id == 1 ? 7 : id == 2 ? 5 : 8;
    if (id < 0 || id >= 17 || fields->size() != width)
      return;
    for (const auto& field : *fields)
      if (!field.is_int())
        return;
    if (auto encoded = base::WriteJson(row))
      std::fprintf(stderr, "layout %u %s\n", sequence, encoded->c_str());
  }
  std::fprintf(stderr, "layout %u done\n", sequence);
}

void SnapshotLayout(content::WebContents* tab) {
  if (!tab || !tab->GetLastCommittedURL().SchemeIsHTTPOrHTTPS())
    return;
  auto* frame = tab->GetPrimaryMainFrame();
  if (!frame || !frame->IsRenderFrameLive())
    return;
  static unsigned sequence = 0;  // Called on the browser UI thread only.
  std::fprintf(stderr, "layout %u requested\n", ++sequence);
  frame->ExecuteJavaScriptInIsolatedWorld(
      kLayoutSnapshot, base::BindOnce(&ReportLayout, sequence),
      content::ISOLATED_WORLD_ID_CONTENT_END);
}
}  // namespace
