// Embeddable virtual pointer. No listeners on the page's inputs, no simulated clicks.
(() => {
  if (window.GuideMouse) return;
  const host = document.createElement("div");
  host.style.cssText = "all:initial;position:fixed;inset:0;pointer-events:none;z-index:2147483646";
  const ui = host.attachShadow({mode:"open"});
  ui.innerHTML = `<style>
    *{box-sizing:border-box;font:15px/1.5 system-ui,sans-serif}
    [hidden]{display:none!important}
    i,aside,nav{position:absolute;left:0;top:0}
    i{width:35px;height:35px;border-radius:50%;border:2px solid #347afa;background:#3386ff22;box-shadow:0 0 0 4px #569cff18}
    svg{position:absolute;left:14px;top:14px;filter:drop-shadow(1px 2px 2px #10254844)}
    nav,aside{border-radius:16px;box-shadow:0 10px 30px #081c412b}
    aside{width:max-content;max-width:min(320px,92vw);padding:13px 17px;background:#fff;color:#12213b;overflow-wrap:anywhere;border:1px solid #dae4f1}
    strong{display:block;color:#215dca;font-size:12px;font-weight:700;margin-bottom:4px}
    nav{display:flex;gap:8px;align-items:center;top:auto;bottom:14px;left:50%;transform:translateX(-50%);color:white;background:#101c30;padding:9px 12px;pointer-events:auto;white-space:nowrap}
    b{font-weight:600;font-size:13px;margin-right:6px}
    button{border:none;background:#dfecff;color:#15334f;cursor:pointer;border-radius:9px;padding:5px 12px}
    button+button{background:#432737;color:#ffb6c4}
    @media(max-width:400px){b{display:none}}
  </style><i><svg width="26" height="29" viewBox="0 0 26 29"><path d="M2 2 L24 16 L14 18 L8 26 Z" fill="white" stroke="#112744" stroke-width="2" stroke-linejoin="round"/></svg></i>
  <aside><strong></strong><span></span></aside><nav><b>GuideMouse</b><button>Pause</button><button>Stop</button></nav>`;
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
        const s=plan[job.done], t=Math.min(1,elapsed/450), u=t*t*(3-2*t);
        pos=[start[0]*(1-u)+innerWidth*s.x*u,start[1]*(1-u)+innerHeight*s.y*u];
        pointer.style.transform="translate("+(pos[0]-17)+"px,"+(pos[1]-17)+"px)";
        if(t===1){
          if(bubble.hidden){
            ui.querySelector("strong").textContent="GuideMouse  ·  "+(job.done+1)+" / "+plan.length;
            ui.querySelector("span").textContent=s.text;
            bubble.hidden=false;
          }
          const x=Math.max(6,Math.min(pos[0]-32,innerWidth-bubble.offsetWidth-6));
          let y=pos[1]-bubble.offsetHeight-26;
          if(y<6) y=pos[1]+32;
          bubble.style.transform="translate("+x+"px,"+Math.max(6,Math.min(y,innerHeight-bubble.offsetHeight-86))+"px)";
        }
        if(elapsed>450+Math.min(5500,1050+s.text.length*42)){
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
