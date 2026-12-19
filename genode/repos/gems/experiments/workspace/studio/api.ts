export type Database={query<T>(sql:string,values?:object):Promise<T>}
export type Props<T>={state:T,act:(method:string,args?:object)=>Promise<boolean>,busy:boolean}
