export type Scalar=number|string|boolean|null
export type Broker={
  rpc<T extends Scalar>(id:string,method:string,args:Scalar):Promise<T>
  discover():Promise<Record<string,{args:string,result:string}>>
  log(message:string):Promise<void>
}
export type Database={query<T>(sql:string,values?:object):Promise<T>}
export type Props<T>={state:T,act:(method:string,args?:object)=>Promise<boolean>,busy:boolean}
