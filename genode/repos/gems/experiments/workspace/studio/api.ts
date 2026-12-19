export type Scalar=number|string|boolean|null
export type Broker={
  rpc<T extends Scalar>(id:string,method:string,args:Scalar):Promise<T>
  discover():Promise<Record<string,{args:string,result:string}>>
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
