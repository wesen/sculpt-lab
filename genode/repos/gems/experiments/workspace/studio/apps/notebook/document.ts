export type Doc={id:number,title:string,body:string,revision:number}
export function documentFields(doc:Doc){
  if(!Number.isSafeInteger(doc.id)||doc.id<0||!Number.isSafeInteger(doc.revision)||doc.revision<0||
    typeof doc.title!=='string'||!doc.title.trim()||doc.title.length>128||
    typeof doc.body!=='string'||doc.body.length>2048)throw Error('invalid document')
  return {id:doc.id,title:doc.title,body:doc.body,revision:doc.revision}
}
