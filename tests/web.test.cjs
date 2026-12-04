// Technical URL parsing checks. No browser data or scientific results are mocked.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const context=vm.createContext({document:{querySelector:()=>({addEventListener(){}}),querySelectorAll:()=>[]},window:{addEventListener(){}},fetch:()=>new Promise(()=>{}),URL,console});
vm.runInContext(fs.readFileSync('review_forge/web/app.js','utf8'),context);
const decode=hash=>JSON.parse(JSON.stringify(context.decodeRoute(hash)));
test('topic, tab and section links retain their destination',()=>{
 assert.deepEqual(decode('#shared-memory/sources'),{id:'shared-memory',view:'sources',target:null});
 assert.deepEqual(decode('#human-agency/section/reading'),{id:'human-agency',view:'overview',target:{kind:'section',id:'reading'}});
 assert.deepEqual(decode('#human-agency/claim/c100'),{id:'human-agency',view:'overview',target:{kind:'claim',id:'c100'}});
});
test('legacy topic and archive links remain valid',()=>{
 assert.equal(decode('#safety').id,'safety');assert.equal(decode('#archive').id,'archive');assert.equal(decode('').id,'');
});
test('invalid fragments cannot become element selectors or source paths',()=>{
 for(const value of ['#../private','#safety/unknown','#safety/claim/../../secret','#safety/claim/%22','#safety/section/']) assert.equal(decode(value),null);
});

test('calendar-only dates do not move to the previous day in western timezones',()=>{
 const previous=process.env.TZ;process.env.TZ='America/Los_Angeles';
 try {assert.match(context.date('2026-12-04'),/^4 /);} finally {if(previous===undefined)delete process.env.TZ;else process.env.TZ=previous;}
});
