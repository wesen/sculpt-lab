// Accept the child_ram and child_caps records emitted by the Fleet init.
export function children(text:string){
  const rows=[]
  for(const row of text.split(/^\+ child /m).slice(1)){
    const child=/^(\w+) .*?\bid: (\d+)/.exec(row)
    const ram=/\+ ram\b.*?\bused: (\d+)([KMG]?)/.exec(row)
    const caps=/\+ caps\b.*?\bused: (\d+)/.exec(row)
    if(!child||!ram||!caps)continue
    const power=['','K','M','G'].indexOf(ram[2])-2
    rows.push({id:+child[2],name:child[1],mib:+ram[1]*1024**power,caps:+caps[1]})
  }
  return rows.sort((a,b)=>a.id-b.id)
}
