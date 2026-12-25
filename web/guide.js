// Embeddable virtual pointer. No listeners on the page's inputs, no simulated clicks.
(() => {
  if (window.GuideMouse) return;
  const host = document.createElement("div");
  host.style.cssText = "all:initial;position:fixed;inset:0;pointer-events:none;z-index:2147483646";
  const ui = host.attachShadow({mode:"open"});
  ui.innerHTML = `<style>
    :host{--paper:#fafafb;--ink:#1d1d1f;--line:#dadadd;--action:#235eab;--on-action:white;--stop:#c23b32}
    @media(prefers-color-scheme:dark){
      :host{--paper:#242426;--ink:#f5f5f7;--line:#515154;--action:#a2c5f2;--on-action:#142842;--stop:#ff8f86}
    }
    *{box-sizing:border-box;font:16px/1.55 system-ui,"Microsoft YaHei UI",sans-serif}
    [hidden]{display:none!important}
    i,aside,nav{position:absolute;left:0;top:0}
    i{width:34px;height:34px;border-radius:50%;border:1.5px solid #386ba4cc;background:#537fb60e}
    svg{position:absolute;left:14px;top:14px;filter:drop-shadow(0 1px 1px #11111452)}
    nav,aside{color:var(--ink);background:var(--paper);border:1px solid var(--line);box-shadow:0 5px 18px #11111424}
    aside{border-radius:20px;width:max-content;max-width:min(350px,94vw);padding:14px 19px;overflow-wrap:anywhere;text-wrap:pretty}
    strong{display:block;font-size:14px;font-weight:600;margin-bottom:5px}
    nav{display:flex;gap:8px;align-items:center;top:auto;bottom:14px;left:50%;transform:translateX(-50%);padding:8px 11px;pointer-events:auto;white-space:nowrap;border-radius:29px}
    b{font-weight:600;font-size:15px;margin:0 9px}
    button{border:0;background:var(--action);color:var(--on-action);cursor:pointer;font-weight:600;font-size:14px;border-radius:20px;min-height:38px;min-width:86px;padding:6px 13px}
    button+button{background:transparent;color:var(--ink);min-width:0}
    button+button::before{content:"";display:inline-block;width:10px;height:10px;background:var(--stop);margin-right:8px;border-radius:2px}
    button:hover{box-shadow:inset 0 0 0 1px currentColor}
    button:focus-visible{outline:2px solid var(--ink);outline-offset:2px}
    @media(max-width:400px){b{display:none}}
  </style><i><svg width="26" height="29" viewBox="0 0 26 29"><path d="M2 2 L24 16 L14 18 L8 26 Z" fill="#232325" stroke="white" stroke-width="2" stroke-linejoin="round"/></svg></i>
  <aside role="status" aria-atomic="true"><strong></strong><span></span></aside><nav aria-label="GuideMouse"><b>GuideMouse</b><button>Pause</button><button>Stop</button></nav>`;
  const [pause, stop] = ui.querySelectorAll("button");
  const pointer = ui.querySelector("i"), bubble = ui.querySelector("aside");
  let paused=false, current=null, pos=[40,40], runId=0;
  function finish(reason) {
    if(!current) return;
    const job=current;
    current=null;
    cancelAnimationFrame(job.frame);
    host.remove();
    job.resolve({state:reason, completed:job.done});
  }
  function toggle() {
    if(!current) return;
    paused=!paused;
    pause.textContent=paused?"Resume":"Pause";
  }
  pause.onclick=toggle;
  stop.onclick=()=>finish("stopped");
  function play(steps) {
    if(current) throw Error("A lesson is already running");
    if(!Array.isArray(steps)||!steps.length||steps.length>12) throw RangeError("Use 1–12 steps");
    const plan=steps.map(s=>{
      if(!s||typeof s.text!=="string"||!s.text.trim()||s.text.length>192||
         ![s.x,s.y].every(v=>Number.isFinite(v)&&v>=0&&v<=1)) throw TypeError("Expected {x,y,text} with unit coordinates");
      return {x:s.x,y:s.y,text:s.text};
    });
    const reduced=matchMedia("(prefers-reduced-motion: reduce)").matches;
    document.documentElement.append(host);
    paused=false;
    pause.textContent="Pause";
    bubble.hidden=true;
    return new Promise(resolve=>{
      const job=current={resolve,done:0,id:++runId};
      let start=pos, elapsed=0, last=performance.now();
      function frame(now){
        if(job!==current) return;
        if(!paused) elapsed+=Math.max(0,Math.min(65,now-last));
        last=now;
        const s=plan[job.done], t=reduced?1:Math.min(1,elapsed/450), u=t*t*(3-2*t);
        pos=[start[0]*(1-u)+innerWidth*s.x*u,start[1]*(1-u)+innerHeight*s.y*u];
        pointer.style.transform="translate("+(pos[0]-17)+"px,"+(pos[1]-17)+"px)";
        if(t===1){
          if(bubble.hidden){
            ui.querySelector("strong").textContent="GuideMouse  ·  "+(job.done+1)+" / "+plan.length;
            ui.querySelector("span").textContent=s.text;
            bubble.hidden=false;
          }
          const x=Math.max(6,Math.min(pos[0]-32,innerWidth-bubble.offsetWidth-6));
          let y=pos[1]-bubble.offsetHeight-36;
          if(y<6) y=pos[1]+46;
          bubble.style.transform="translate("+x+"px,"+Math.max(6,Math.min(y,innerHeight-bubble.offsetHeight-86))+"px)";
        }
        if(elapsed>(reduced?0:450)+Math.min(5500,1050+s.text.length*42)){
          job.done++;
          if(job.done===plan.length) return finish("completed");
          start=pos;elapsed=0;bubble.hidden=true;
        }
        job.frame=requestAnimationFrame(frame);
      }
      job.frame=requestAnimationFrame(frame);
    });
  }
  window.GuideMouse=Object.freeze({play,stop:()=>finish("stopped"),pause:()=>{if(!paused)toggle()},
    resume:()=>{if(paused)toggle()},status:()=>({active:!!current,paused:!!current&&paused,completed:current?.done||0})});
})();
