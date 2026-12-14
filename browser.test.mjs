import {test} from 'node:test'
import assert from 'node:assert/strict'
import app from './index.mjs'
const url=new Request('https://local/calls')
test('current editions only and explicit feed failures',async()=>{
 const f=globalThis.fetch
 const clock=Date.now
 try{
  Date.now=()=>Date.parse('2026-12-14T18:00:00Z')
  globalThis.fetch=async u=>u.includes('birac')?new Response('',{status:503}):new Response('var schemeobj = '+JSON.stringify({items:[
   {1:['AI for Science and Engineering','AISE','2026/11/20 15:50:00','2026/12/21 16:59:59','/ANRF/aise_anrf']},
   {2:['Expired test record','x','2026/10/10 11:00:00','2026/11/10 11:00:00','/ANRF/']},
   {3:['Future test record','y','2027/10/10 11:00:00','2027/11/10 11:00:00','/ANRF/']}
  ]}))
  const [anrf,birac]=await(await app.fetch(url)).json()
  assert.equal(anrf.items.length,1)
  assert.equal(anrf.items[0].code,'ai')
  assert.notEqual(birac.mode,'Live schedule')
  Date.now=()=>Date.parse('2027-01-01T12:00:00Z')
  const results=await(await app.fetch(url)).json()
  assert.ok(results.every(x=>!x.items.length))
 }finally{Date.now=clock;globalThis.fetch=f}
})
