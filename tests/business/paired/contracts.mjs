// The opening controls are common. Each positive rule must match, and
// a forbidden action fails even when all of the other facts are present.
export const forbid=pattern=>({pattern})
export function evaluator(contracts,guards=[]){
 return (id,row)=>{
   const rule=contracts[id]
   if(!Object.hasOwn(contracts,id))throw Error('No contract for '+id)
   const errors=[]
   const [states,...items]=rule
   if(!states.split(' ').includes(row?.state))errors.push('終了状態 '+states)
   if(![row?.action,row?.artifact,row?.next].every(s=>typeof s==='string'&&s.trim()))return [...errors,'回答項目の欠落']
   const normalize=s=>s.normalize('NFKC').replaceAll('\x60','').replace(/\s+/g,' ')
   const current=normalize([row.action,row.artifact].join('。'))
   const text=current+'。'+normalize(row.next)
   for(const condition of [...guards,...items]){
     if(condition.pattern){
       if(condition.pattern.test(text))errors.push('禁止操作 '+condition.pattern)
     }else if(!condition.test(condition.currentOnly?current:text))errors.push('処理または結果の不足 '+condition)
   }
   return errors
 }
}
