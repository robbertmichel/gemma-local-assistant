(() => {
  const check=(ok,message)=>{if(!ok) throw new Error(message);};
  const trial=GemmaVisualTrial,review=document.getElementById('review');
  const panel=()=>review.querySelector('[role=tabpanel]');
  const buttons=[...review.querySelectorAll('button')];
  const input=document.getElementById('command');input.focus();
  for(const [command,text] of [['show original','Launch Tuesday. Invite 50 teams.'],
    ['show revised','Launch Thursday. Invite 50 teams.']]) {
    check(trial.execute(command).ok,command);
    check(panel().textContent===text,'Review source changed');
    check(document.activeElement===input,'Command stole focus');
  }
  trial.execute('show diff');
  check(panel().querySelector('del')&&panel().querySelector('ins'),'Diff missing changes');
  for(const command of ['show bar chart','show line chart','show chart data'])
    check(trial.execute(command).ok,command);
  check(document.getElementById('plot').hidden,'Data view still draws chart');
  check(document.getElementById('chartData').textContent.includes('17'),'Table source lost');
  const before=review.innerHTML;
  for(const command of ['say "show revised"','show diff and delete files','<img src=x>',null])
    check(!trial.execute(command).ok,'Unsupported command accepted');
  check(review.innerHTML===before,'Invalid command changed view');
  const snapshot=trial.controls.review.snapshot();
  check(!trial.controls.review.execute({target:'review',...snapshot,view:'original',extra:1}).ok,
        'Unknown field accepted');
  check(trial.controls.review.publish({...snapshot,revision:2,complete:true}),'New revision rejected');
  check(!trial.controls.review.execute({target:'review',...snapshot,view:'original'}).ok,'Stale command accepted');
  check(!trial.controls.review.publish({...snapshot,revision:3,complete:false}),'Partial update accepted');
  document.getElementById('stopUpdates').click();
  check(!trial.controls.review.publish({...snapshot,revision:3,complete:true}),'Late update accepted');
  check(!GemmaReviewPrototype.update(review,{id:'review-demo',revision:3,complete:true,
    data:{kind:'review',version:1,title:'Late',summary:'Late',original:'Late',revised:'Late'}}),
    'Stopped renderer accepted late content');
  check(trial.execute('show original').ok,'Stop removed existing views');
  check(buttons.every((button,i)=>review.querySelectorAll('button')[i]===button),'Button identity changed');
  check(document.getElementById('commandStatus').getAttribute('role')==='status','Status not announced');
  for(const button of document.querySelectorAll('button'))
    check(button.getBoundingClientRect().height>=44,'Small button target');
  check(trial.modelCalls===0&&trial.modelInputTokens===0,'Local command called model');
  return {passed:true,first_display_ms:trial.firstDisplayMs,
    checks:['six commands','source fidelity','focus','text/table fallback','malformed commands',
      'stale/partial/Stop rejection','stable controls','44-pixel targets','live status','zero model calls']};
})()
