const assert = require('node:assert/strict');
const fs = require('node:fs');
const js = fs.readFileSync('index.html','utf8').split('<script>')[1].split('</script>')[0];
const section = (start,end) => js.slice(js.indexOf('function '+start+'('),js.indexOf('function '+end+'('));
const makeHelpers = new Function('discoveryAudit', `
 const today='2026-12-14', h=String, tasteNorm=s=>s.toLowerCase();
 const tasteWords=()=>[{kind:'artiest',term:'Lokale artiest',weight:2}];
 const tasteSignals=()=>[], tasteGenres=()=>[], tasteProfile=()=>({genres:[],examples:0});
 const tasteManualEffect=()=>({matched:[],impact:0}), dnaScore=()=>({boost:0,hit:[]});
 const listeningBoost=re=>0, rejectionPenalty=e=>0, listeningHistoryBoost=e=>0;
 const discoverySourceHealth={venues:{Podium:{status:'ok',links_seen:0}}};
 ${section('tasteResult','tasteMarkup')}
 ${section('watchMarkup','reviewQueueIntro')}
 return {tasteResult,scoreDetails,watchMarkup,sourceCoverageMarkup};
`);
const helpers=makeHelpers({watch:{sources:{},unverified:[
 {title:'Lokale artiest',source:'Agenda',url:'https://example.org/a'},
 {title:'Onbekend',source:'Agenda',url:'https://example.org/b'},
 {title:'Razorlight',source:'Agenda',url:'https://example.org/c'}
]}});
assert.equal(helpers.tasteResult({quality:10,value:10}).score, helpers.tasteResult({quality:2,value:2}).score);
assert.match(helpers.scoreDetails({quality:9,value:7}),/Prijs-kwaliteit · 7/);
assert.match(helpers.sourceCoverageMarkup(),/Waarschuwing/);
assert.match(helpers.watchMarkup(),/Lokale artiest/);
assert.match(helpers.watchMarkup(),/Razorlight/);
assert.doesNotMatch(helpers.watchMarkup(),/Onbekend/);
console.log('ConcertRadar V3 app checks passed');

const broken=makeHelpers({coverage:{latest:{start:'2026-12-14',venues:{
 Podium:{status:'ok',links_seen:7,checked:7,failed:7,pending:0,events:0}
}}}});
assert.match(broken.sourceCoverageMarkup(),/Broncontrole: 0\/1/);
assert.match(broken.sourceCoverageMarkup(),/alle extracties mislukt/);
