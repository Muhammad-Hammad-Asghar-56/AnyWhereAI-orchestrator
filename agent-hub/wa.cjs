const {Client,LocalAuth}=require('whatsapp-web.js')
const fs=require('node:fs')
const phone=fs.readFileSync('config.toml','utf8').match(/^whatsapp\s*=\s*"\+(\d+)"/m)[1]
const client=new Client({
 authStrategy:new LocalAuth({dataPath:'./data/wa'}),
 puppeteer:{headless:true,executablePath:process.env.EDGE_PATH || 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'},
 pairWithPhoneNumber:{phoneNumber:phone,showNotification:true,intervalMs:180000}
})
async function api(path,body){
 const response=await fetch('http://127.0.0.1:8765/'+path,{
 headers:{Authorization:'Bearer '+process.env.HUB_TOKEN,'Content-Type':'application/json'},
 method:body?'POST':'GET',body:JSON.stringify(body)})
 if(!response.ok) throw Error('Hub unavailable')
 return response.json()
}
function allowed(m,own){
 return own===phone+'@c.us' && m.fromMe && m.from===own && m.to===own &&
 m.type==='chat' && /^!hub\s+\S/.test(m.body)
}
client.on('code',code=>console.log('Enter in WhatsApp Linked devices > Link with phone number:',code))
client.on('ready',()=>{
 if(client.info.wid.user!==phone) return client.destroy()
 console.log('WhatsApp ready. Send !hub ping to yourself.')
})
client.on('message_create',async m=>{
 const own=client.info?.wid?._serialized
 if(!allowed(m,own))return
 try{
 let result=await api('tasks',{goal:m.body.slice(5).trim(),event:m.id._serialized})
 const id=result.id
 while(id && ['queued','running',undefined].includes(result.status)){
 await new Promise(resolve=>setTimeout(resolve,1500))
 result=await api('tasks/'+id)
 }
 await client.sendMessage(own,'Hub • '+(result.answer || result.status),{sendSeen:false,linkPreview:false})
 }catch{console.error('WhatsApp task failed')}
})
module.exports={allowed,phone}
if(require.main===module)console.log('WhatsApp disabled. Use Agentic Hub on Slack.')

