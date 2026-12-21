const $ = id => document.getElementById(id);
const names = {reversi:'黑白棋',gomoku:'五子棋',go:'围棋'};
const verbs = {place:'落子',dead:'移除死子',pass:'虚着',agree:'确认数子',resume:'续弈',undo:'悔棋',resign:'认负'};
let state = {}, token, busy=false, hints=true, paused=false, playing=false;
const modal=$('modal');
const visible = (id, show) => $(id).hidden=!show;
const text = (id, value) => $(id).textContent=value;
const click = (id, action) => $(id).onclick=action;
function notice(message,error=false) {
  $('notice').classList.toggle('error',error);
  text(modal.open?'msg':'notice',message);
}
async function send(cmd,data={},message='') {
  if(busy) {
    if(cmd!=='poll') notice('上一步正在处理，请稍后重试',true);
    return;
  }
  busy=true;
  try {
    const res=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({cmd,rev:state.rev,token,...data})});
    const reply=await res.json();
    if(reply.error) return notice(reply.error,true);
    if(cmd==='poll' && reply.rev===state.rev) return;
    if(reply.token) token=reply.token;
    state=reply;
    if(cmd!=='poll') modal.close();
    if(['load','undo'].includes(cmd)) paused=true;
    if(['new','restart'].includes(cmd)) paused=false;
    if(!state.replay || state.moves.length>=state.total) playing=false;
    draw();
    notice(message);
  } catch(error) { notice('连接异常，请检查本地服务',true); console.error(error); }
  finally { busy=false; }
}
function board(s) {
  const n=s.n||8, grid=$('board'), last=(s.moves||[]).at(-1);
  grid.style.setProperty('--size',n);
  grid.className=s.kind||'reversi';
  const cells=[];
  for(let i=0;i<n*n;i++) {
    const row=Math.floor(i/n)+1,col=i%n+1, stone=s.board?.[i];
    const cell=document.createElement('button');
    cell.className='cell';
    cell.setAttribute('aria-label',row+'行'+col+'列');
    if(row===1) cell.innerHTML='<span class="col">'+col+'</span>';
    if(col===1) cell.innerHTML+='<span class="row">'+row+'</span>';
    if(stone) cell.innerHTML+='<b class="'+(stone===1?'black':'white')+'"></b>';
    if(hints && s.legal?.includes(i)) cell.classList.add('legal');
    if(last?.[0]==='place'&&last[1]===row&&last[2]===col) cell.classList.add('last');
    cell.onclick=()=>s.kind?send(s.phase==='scoring'?'dead':'place',{row,col}):show('configure','新对局');
    cells.push(cell);
  }
  grid.replaceChildren(...cells);
}
function draw() {
  const s=state, moves=s.moves||[], live=s.kind&&!s.result&&!s.replay;
  const turn=s.turn===1?'黑方':'白方', waiting=s.side&&!s.ready, scoring=s.phase==='scoring';
  text('title',names[s.kind]||'棋间');
  text('info',s.kind?s.n+' × '+s.n+'　'+(s.replay?'录像回放':s.side?'联机对局':'本机对局'):'选择棋种，开始一局');
  text('status',s.side?'房间 '+s.code+'　你执'+(s.side===1?'黑':'白'):
       s.replay?'回放进度　'+moves.length+' / '+s.total:s.result?'本局结束':s.kind?'第 '+(moves.length+1)+' 步　剩余悔棋 '+(3-s.undos)+' 次':'准备开局');
  text('turn',!s.kind?'请选择新对局':waiting?'等待对手加入':s.result||
    (turn+(scoring?'确认数子':s.ai&&!paused?'思考中':'行棋')));
  text('players','');
  s.labels.forEach((name,i)=>{
    const div=document.createElement('div');
    div.className='player'+(live&&s.turn===i+1?' current':'');
    div.innerHTML='<b class="'+(i?'white':'black')+'"></b><span></span><strong></strong>';
    div.querySelector('span').textContent=(i?'白方　':'黑方　')+name;
    if(s.kind) div.lastChild.textContent=s.kind==='go'?'提 '+s.taken[i]+' 子':s.board.filter(x=>x===i+1).length+' 子';
    $('players').append(div);
  });
  const tips={reversi:(s.passes?'对手无合法落点，自动跳过。':'')+'浅色点为合法位置，橙色点为最后一手',
    go:scoring?'黑 '+s.score[0]+'　白 '+s.score[1]+'　点击移除死子，已确认 '+s.approvals+' / 2':'点击交叉点落子，连续两次虚着进入数子。白贴 7.5 目',
    gomoku:'点击交叉点落子，横、竖或斜向连成五子即胜'};
  text('tips',tips[s.kind]||'可先登录双方账号，也可直接以游客身份对局');
  visible('tips',hints);
  text('hint',hints?'隐藏提示':'显示提示');
  board(s);
  visible('actions',s.kind&&!s.replay);
  visible('replay',s.replay);
  visible('pass',live&&s.kind==='go'&&!scoring);
  visible('agree',scoring);visible('resume',scoring);
  visible('pause',s.ai);visible('step',s.ai&&paused);
  text('pause',paused?'继续 AI':'暂停 AI');
  $('undo').disabled=waiting||!moves.length||s.undos>=3;
  $('restart').disabled=!!waiting;
  for(const id of ['resign','pass','agree','resume']) $(id).disabled=!live||s.ai||waiting||(s.side&&s.side!==s.turn);
  $('setup').disabled=!!(s.side||live||s.replay);
  $('account').disabled=$('join').disabled=$('setup').disabled;
  $('archive').disabled=s.replay;
  $('seek').max=s.total;
  $('seek').value=moves.length;
  $('prev').disabled=!moves.length;
  $('next').disabled=$('play').disabled=moves.length>=s.total;
  text('play',playing?'暂停':'播放');
  text('count',moves.length+' 步');
  text('log',moves.length?'':'暂无行棋记录');
  $('log').scrollTop=0;
  moves.forEach(([verb,r,c],i)=>{
    const line=document.createElement('div');
    line.className='line';
    line.innerHTML='<span>'+String(i+1).padStart(2,'0')+'</span>'+verbs[verb]+(r?'　('+r+', '+c+')':'');
    $('log').prepend(line);
  });
}
function options(){
  for(const [i,id] of ['black','white'].entries()){
    const select=$(id), prev=select.value;
    const values=[state.users[i]||'游客','AI 1级 · 随机','AI 2级 · 评分'];
    if($('kind').value==='gomoku') values.push('AI 3级 · MCTS');
    select.replaceChildren(...values.map((name,k)=>new Option(name,k?'ai'+k:'human')));
    select.disabled=$('side').value!=='0';
    if(!select.disabled&&Array.from(select.options).some(o=>o.value===prev)) select.value=prev;
  }
}
function show(panel,title){
  for(const f of document.forms) f.hidden=f.id!==panel;
  text('dialogTitle',title);text('msg','');
  options();
  $('seat').replaceChildren(...state.users.map((u,i)=>new Option((i?'白方　':'黑方　')+(u||'游客'),i+1)));
  $('password').value=$('username').value='';
  $('save').disabled=!state.kind;
  $('load').disabled=$('watch').disabled=!!state.side;
  text('mine',state.mine.length?'':'登录账号后可查找关联录像');
  for(const file of state.mine){
    const button=document.createElement('button');
    button.textContent=file;
    button.onclick=()=>$('file').value=file;
    $('mine').append(button);
  }
  modal.showModal();
}
for(const f of document.forms) f.onsubmit=e=>e.preventDefault();
click('close',()=>modal.close());
click('setup',()=>show('configure','新对局'));
click('account',()=>show('auth','玩家账号'));
click('join',()=>show('connect','加入联机对局'));
click('archive',()=>show('files','存档与回放'));
$('kind').onchange=$('side').onchange=options;
click('start',()=>send('new',{kind:$('kind').value,size:$('size').value,side:$('side').value,modes:[$('black').value,$('white').value]},'对局已创建'));
click('connectBtn',()=>send('join',{code:$('code').value.trim()},'已加入房间'));
for(const id of ['login','register','logout']) click(id,()=>{
  const password=$('password').value;
  $('password').value='';
  send(id,{seat:$('seat').value,name:$('username').value.trim(),password},id==='logout'?'已退出账号':'登录成功');
});
for(const id of ['save','load','watch']) click(id,()=>send(id==='watch'?'replay':id,{file:$('file').value.trim()},id==='save'?'已保存录像 '+$('file').value:'已打开录像'));
for(const id of ['pass','agree','resume','restart','resign','undo','exit']) click(id,()=>send(id));
click('hint',()=>{hints=!hints;draw()});
click('pause',()=>{paused=!paused;draw()});
click('step',()=>send('ai'));
click('play',()=>{playing=!playing;draw()});
function seek(step){send('seek',{step})}
$('seek').onchange=()=>seek(+$('seek').value);
click('prev',()=>seek(state.moves.length-1));
click('next',()=>seek(state.moves.length+1));
send('open');
setInterval(()=>{
  if(busy||!token||modal.open)return;
  if(state.side)send('poll');
  else if(playing)seek(state.moves.length+1);
  else if(state.ai&&!paused)send('ai');
},650);
