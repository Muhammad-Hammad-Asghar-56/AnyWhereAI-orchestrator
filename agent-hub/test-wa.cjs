const {allowed,phone}=require('./wa.cjs')
const assert=require('node:assert/strict')
const own=phone+'@c.us'
const m={fromMe:true,from:own,to:own,type:'chat',body:'!hub ping'}
assert(allowed(m,own))
for(const change of [{fromMe:false},{to:'someone'},{body:'Hub • pong'},{body:'hello'}]){
 assert(!allowed({...m,...change},own))
}
console.log('WhatsApp routing passed')

