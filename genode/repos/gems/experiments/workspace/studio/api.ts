export type Scalar=number|string|boolean|null
export type Message=Scalar|Record<string,Scalar>
type Kind='number'|'string'|'boolean'|'null'
type Signature=Kind|Record<string,Kind>
type Cancel=()=>void
export type CursorRow={seq:number,done:boolean}
export type WorkerHandle={
  call<T extends Message>(method:string,args:Message):Promise<T>
  stream<T extends CursorRow & Record<string,Scalar>>(method:string,after?:number):AsyncIterable<T>
}
export type System={
  now():number // elapsed microseconds in this worker
  after(ms:number,callback:()=>void|Promise<void>):Cancel
  on<T>(name:string,listener:(value:T)=>void):Cancel
  emit<T>(name:string,value:T):void
  worker(id:string):WorkerHandle
}
export type Network={get(path:string,handler:()=>object|Promise<object>):void}
export type Broker={
  rpc<T extends Message>(id:string,method:string,args:Message):Promise<T>
  discover():Promise<Record<string,{args:Signature,result:Signature}>>
  log(message:string):Promise<void>
}
export type Database={query<T>(sql:string,values?:object):Promise<T>}
export type Props<T>={state:T,act:(method:string,args?:object)=>Promise<boolean>,busy:boolean,refresh:()=>Promise<boolean>}

export type Entry={name:string,directory:boolean,size:number}
export type Directory={list(path:string):Promise<Entry[]>}
export type Profile={completed:number,failed:number,totalUs:number,lastUs:number}
export type Application={id:string,title:string,state:string,epoch:number,version:number,window:boolean,profile?:Profile}
export type Inspection<T=Application>={at:number,report:string,apps:T[]}
export type Release=Application & {imports:string[],exports:string[],logs:string[],candidate?:number}
export type Observer<T=Application>={observe():Promise<Inspection<T>>}
export type Operator=Observer<Release> & {deploy(id:string,version:number):Promise<number>}
export type SharedText={readFile(name:string):Promise<string>,writeFile(name:string,body:string,expected:string|null):Promise<number>}
