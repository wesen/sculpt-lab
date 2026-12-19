import type {System} from '../../api'

export type Sample={seq:number,us:number,done:boolean}

export default function pulse({now,after,on,emit}:System){
  const samples:Sample[]=[]
  let seq=0
  on<number>('sample',us=>{
    samples.push({seq:++seq,us,done:false})
    if(samples.length>60)samples.shift() // one minute at Monitor's one-second cadence
  })
  function tick(){
    emit('sample',now())
    after(1000,tick)
  }
  after(1000,tick)
  return {methods:{
    next({after}:{after:number}){
      if(!Number.isSafeInteger(after)||after<0)throw Error('invalid cursor')
      return samples.find(row=>row.seq>after)??{seq:after,us:0,done:true}
    }
  }}
}
