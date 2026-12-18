// Test package only. Interrupt the first two attempts at a single edit.
import receive from './service'
export default function fault(topic:string,text:string) {
  const reply=receive(topic,text)
  if (reply?.[0]==='commit') {
    const seq=JSON.parse(text).seq
    if (seq===1 || seq===2) reply[0]=seq===1?'before':'after'
  }
  return reply
}
