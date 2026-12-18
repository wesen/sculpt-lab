// Inline paths keep the illustration independent of fonts and network loading.
export function Mark() {
  return <svg aria-hidden="true" width="34" height="36" viewBox="0 0 36 38" fill="none">
    <path d="M2 10 13 4v26L2 36z" fill="#0a5b4d"/>
    <path d="M16 6 27 0v13l-11 6z" fill="#247967"/>
    <path d="M16 22 34 12v9L16 31z" fill="#68a487"/>
  </svg>
}

export const colors = [
  ['#e2ede4','#ffc384','#a4c4af','#58917d','#226354','#164e42'],
  ['#f4ead6','#ed9569','#dcc29a','#b38564','#7c5749','#513c3d'],
  ['#e3ecf1','#f6c79e','#aec6d4','#7796ad','#476685','#30475e'],
  ['#f0e9ef','#ffb789','#c2adc1','#9a809f','#695379','#423451'],
]
export function tone(host: string) {
  let hash = 0
  for (const c of host) hash = Math.imul(31, hash) + c.charCodeAt(0) | 0
  return colors[Math.abs(hash) % colors.length]
}

export function Landscape({palette = colors[0]}: {palette?: string[]}) {
  const [sky, sun, far, middle, near, ink] = palette
  return <svg className="landscape" viewBox="0 0 480 172" preserveAspectRatio="xMidYMid slice"
      fill="none" aria-hidden="true">
    <path fill={sky} d="M0 0h480v172H0z"/>
    <circle cx="312" cy="63" r="32" fill={sun}/>
    <g stroke={ink} strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round">
      <path d="M209 39q6-1 10 4 1-6 8-8M238 25q4 0 7 3 1-4 6-5M236 51q4-1 7 3 1-4 6-5"/>
    </g>
    <path fill={far} d="M0 60Q46 33 85 60t67 22c43-2 57-34 98-18s55 37 115 8 84-3 115-28v128H0z"/>
    <path fill={middle} d="M0 47c41 4 76 42 117 45 32 3 40-13 93-3s96 25 144 6c54-21 75-43 126-44v121H0z"/>
    <path fill={near} d="M0 64c48-4 84 34 130 42s98-15 169 8c72 23 121-31 181-37v95H0z"/>
    <path fill={sky} d="M130 172c24-19 71-27 127-33s86-10 82-17c-5-7-31-12-45-15 21 1 68 9 67 17-1 11-19 17-79 26-25 4-53 13-63 22z"/>
    <path fill={ink} d="M0 104c43 6 55 24 91 32 30 6 52 19 64 36H0zM480 96c-41 11-72 47-117 49s-64 8-82 27h199z"/>
    <g fill={ink}>
      {[[23,69,1.1],[49,93,.9],[76,102,.8],[99,123,.55],[389,110,.81],[408,82,1.15],[441,69,1.3],[462,94,.9]].map(([x,y,k]) =>
        <path key={x} transform={`translate(${x} ${y}) scale(${k})`}
          d="M0 0l-6 21 3-1-8 16 4-1-7 15h13v17h2V50h13L7 35l4 1-8-16 3 1z"/>)}
    </g>
    <g stroke={sky} strokeWidth=".9" opacity=".35" strokeLinecap="round">
      <path d="M255 125q16-2 32 0M226 129h22M405 152q20-5 40-17M18 139q40 4 58 18"/>
    </g>
  </svg>
}
