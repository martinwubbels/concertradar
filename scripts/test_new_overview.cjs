// Deterministic offline checks for the combined concerts/festivals overview.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const html=fs.readFileSync('index.html','utf8');
const script=html.split('<script>')[1].split('</script>')[0];
const first=script.indexOf('function isFestivalEvent(e){');
const last=script.indexOf('function ratingOf(e)',first);
assert(first>0&&last>first,'Overview helpers found');
const ctx={
 catalog:[],discovery:[],status:{},
 seed:[],nationalSeed:[],liveEvents:[],
 state:{newOrder:'found',newKind:'all',newDecision:'all'},
 updated:'2026-11-27T09:00:00Z'
};
const prefix=[
 'const today="2026-11-27";',
 'const seed=ctx.seed,nationalSeed=ctx.nationalSeed,liveEvents=ctx.liveEvents;',
 'const discoveryEvents=ctx.discovery,discoveriesUpdated=ctx.updated;',
 'const state=ctx.state,all=()=>ctx.catalog;',
 'const discoverySourceHealth=ctx.health||{generated_at:"2026-11-27T09:00:00Z",venues:{"Test podium":{status:"ok",links_seen:5,url:"https://example.org/agenda"}}};',
 'const discoveryAudit=ctx.audit||null;',
 'const statusOf=e=>ctx.status[e.id]||"";',
 'const suggestionIdentity=e=>String(e.name||"").toLowerCase().replace(/[^a-z0-9]/g,"")+"|"+e.date;',
 'const h=x=>String(x??"").replace(/&/g,"&amp;").replace(/</g,"&lt;");',
 'const dt=x=>x;',
 'const tasteResult=e=>({score:8.1});',
 'const euro=x=>"€ "+x;',
 'const distanceKm=e=>e.km??null;',
 'const hasDirectConcertLink=e=>Boolean(e.url);',
 'const concertLink=e=>e.url||"https://example.org/search";'
].join('\n');
ctx.audit={coverage:{latest:{start:'2026-11-27',venues:{'Test podium':{status:'ok',checked:3,failed:1,pending:0,events:2}}}},review:{generated_at:'2026-11-27T09:00:00Z',stats:{checked:3,failed:1},results:[{source_url:'https://example.org/event/missing',link_title:'Missing band',source_venue:'Testpodium',reason:'no_music_event_schema'},{source_url:'https://example.org/event/a',link_title:'Already listed',reason:'no_music_event_schema'},{source_url:'javascript:alert(1)',link_title:'Unsafe',reason:'error'}]},promotion:{approved:0,skipped:{unconfirmed_schema:2}}};
const fn=new Function('ctx',prefix+'\n'+script.slice(first,last)+'\nreturn {isFestivalEvent,newOverviewData,newDashboardMarkup,newMarkup,newEntryMarkup,shortlistMarkup,candidateProposalUrl,radarAuditMarkup,priceMatches,distanceMatches};')(ctx);
const e=(id,name,date,opts={})=>({id,name,date,venue:'Testpodium',city:'Groningen',genre:'Americana',url:'https://example.org/event/'+id,...opts});
ctx.liveEvents.push(e('f','TakeRoot 2027','2027-11-06',{verification:'historical_unverified'}));
ctx.catalog.push(...ctx.liveEvents,e('a','New Americana Show','2027-01-03',{verification:'auto_verified_schema',source_checked_at:'2026-11-27T08:00:00Z'}));
ctx.discovery.push(
 e('d','Fresh Country Act','2027-04-04',{first_seen_at:'2026-11-27T10:00:00Z'}),
 e('z','New Bluegrass Festival','2027-06-05',{event_kind:'festival',first_seen_at:'2026-11-27T11:00:00Z'}),
 e('dup','TakeRoot 2027','2027-11-06',{event_kind:'festival'}),
 e('past','Past Show','2026-11-20'),
 e('old','New Americana Show','2027-01-03')
);
const data=fn.newOverviewData();
assert.equal(data.concerts.length,2,'Catalog auto and new candidate, no duplicates/past');
assert.equal(data.festivals.length,2,'Future known and new festivals are visible');
assert.equal(data.festivals.filter(x=>x.event.name==='TakeRoot 2027').length,1,'No duplicate festival');
assert.equal(data.concerts[0].event.id,'d','Most recent found shown first');
const markup=fn.newMarkup();
assert(markup.includes('Nieuwe concertvondsten (2)'));
assert(markup.includes('Aankomende festivals (2)'));
assert(markup.includes('Kandidaat uit podiumagenda'));
assert(markup.includes('Beoordelingswachtrij'));
assert(markup.includes('Broncontrole: 1/1'));
assert(markup.includes('Controle op gemiste concerten: 1 onopgeloste bronlinks'));
assert(markup.includes('Missing band'));
assert(!fn.radarAuditMarkup().includes('Already listed'));
assert(!fn.radarAuditMarkup().includes('javascript:alert'));
assert(markup.includes('unconfirmed_schema (2)'));
assert(markup.includes('Voorstel voor masterlijst'));
assert(markup.includes('review-candidate.yml'),'Invalid sample ID does not trigger an issue');
assert(fn.candidateProposalUrl({id:'suggestion-2027-04-04-freshcountryact',name:'Fresh Country Act',date:'2027-04-04',venue:'Podium',url:'https://example.org/event'})
 .includes('/issues/new?'),'Valid candidate receives a prefilled GitHub review issue');
assert(markup.includes('data-review-queue="toggle"'));
assert(markup.includes('Bekend concert of festival uit masterlijst'));
assert(markup.includes('data-action="shortlisted"'),'Shortlist button for concerts and festivals');
assert(markup.includes('data-action="interested"'));
assert(markup.includes('data-action="rejected"'));
assert(markup.includes('data-new-kind="festival"'));
assert(markup.includes('data-new-kind="concert"'));
assert(markup.includes('data-new-kind="all"'));
assert(markup.includes('tickets controleren'));
assert(fn.newDashboardMarkup().includes('data-tab="new"'));
assert(fn.newDashboardMarkup().includes('data-action="shortlisted"'),'Shortcut on start screen');
assert(fn.newDashboardMarkup().includes('data-action="rejected"'),'Reject from start screen');
ctx.state.newQueueOnly=true;
assert(!fn.newMarkup().includes('Bekend concert of festival uit masterlijst'),'Queue contains candidates only');
ctx.state.newQueueOnly=false;
ctx.state.newDecision='pending';
ctx.status.d='shortlisted';
assert(!fn.newMarkup().includes('Fresh Country Act'),'Shortlisted show hidden by pending filter');
assert(fn.shortlistMarkup().includes('Fresh Country Act'),'Shortlisted candidate appears in saved list');
assert(fn.shortlistMarkup().includes('Mijn shortlist (1)'),'Shortlist count');
ctx.status.d='interested';
assert(!fn.shortlistMarkup().includes('Fresh Country Act'),'Interested moves out of shortlist');
assert(!fn.newMarkup().includes('Fresh Country Act'),'Interested show hidden by pending filter');
ctx.state.newKind='festival';
assert(!fn.newMarkup().includes('Nieuwe concertvondsten ('),'Festival-only filter');
ctx.state.newOrder='event';
assert.equal(fn.newOverviewData().concerts[0].event.id,'a','Date sort works');
assert(script.includes("dashboardUpcomingMarkup()+newDashboardMarkup()"),'Focused dashboard still includes discoveries');
assert(script.includes("state.tab==='shortlist'?shortlistMarkup()"),'Shortlist tab is wired');
assert(html.includes('data-action="shortlisted"'),'Shortlist action available on event card');
assert(html.includes('Nieuw & festivals'),'Easy-to-find navigation');
ctx.state.newKind='all';ctx.state.newDecision='all';
ctx.discovery.push(e('cover','A Tribute Band','2027-10-01',{cover_review:true}));
assert(!fn.newMarkup().includes('A Tribute Band'),'low-priority candidate hidden by default');
ctx.state.newShowLow=true;
assert(fn.newMarkup().includes('A Tribute Band'),'low-priority candidate remains accessible');
ctx.state.newShowLow=false;ctx.status.cover='shortlisted';
assert(fn.newMarkup().includes('A Tribute Band'),'personal choice remains visible');
ctx.state.newShowLow=true;
ctx.state.newSearch='fresh country';
assert(fn.newMarkup().includes('Fresh Country Act'));
assert(!fn.newMarkup().includes('A Tribute Band'));
ctx.state.newSearch='';
ctx.state.newEvidence='candidate';
assert(!fn.newMarkup().includes('Bekend concert of festival uit masterlijst'));
ctx.state.newEvidence='';
ctx.discovery[0].price=25;ctx.discovery[0].km=40;
ctx.state.newPrice='25';ctx.state.newDistance='50';
assert(fn.newMarkup().includes('Fresh Country Act'));
assert(!fn.newMarkup().includes('A Tribute Band'));
assert(fn.priceMatches({price:0},'free'));
assert(!fn.priceMatches({price:null},'free'));
assert(fn.priceMatches({price:null},'unknown'));
assert(!fn.distanceMatches({km:null},'50'));
assert(fn.distanceMatches({km:0},'50'));
ctx.state.newPrice='';ctx.state.newDistance='';ctx.state.newLimit=1;
assert(fn.newMarkup().includes('data-new-more'));
console.log('New concerts and festivals shortlist overview tests passed');