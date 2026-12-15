import {useEffect,useRef,useState} from 'react';

// Independent canvas grid: each light has a 0.3/second chance of changing.
function Shimmer(){
 const ref=useRef(null);
 useEffect(()=>{const canvas=ref.current,ctx=canvas.getContext('2d');let timer,lights=[],cols=34,rows=34;const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
 const draw=(initial=false)=>{const w=canvas.clientWidth,h=canvas.clientHeight,dpr=Math.min(devicePixelRatio,2);if(initial){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);lights=Array.from({length:cols*rows},()=>Math.random()*.4)}ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);const unit=w/133.02;lights.forEach((opacity,i)=>{if(!initial&&Math.random()<.3*.05)lights[i]=Math.random()*.4;const x=Math.floor(i/rows)*4*unit,y=(i%rows)*4*unit;ctx.clearRect(x,y,1.5*unit,1.5*unit);ctx.fillStyle=`rgba(255,255,255,${lights[i]})`;ctx.fillRect(x,y,1.5*unit,1.5*unit)});};
 let visible=true;const vio=new IntersectionObserver(([e])=>{visible=e.isIntersecting},{threshold:0});vio.observe(canvas);const ro=new ResizeObserver(()=>draw(true));ro.observe(canvas);draw(true);if(!reduced)timer=setInterval(()=>{if(!document.hidden&&visible)draw()},50);return()=>{clearInterval(timer);ro.disconnect();vio.disconnect()};},[]);
 return <span className="shimmer" aria-hidden="true"><canvas ref={ref}/></span>
}
function Stat({value,prefix='',suffix,label}){
 const ref=useRef(null); const [shown,setShown]=useState(value);
 useEffect(()=>{let frame=0,first=true;const io=new IntersectionObserver(([entry])=>{if(first){first=false;if(entry.boundingClientRect.top<innerHeight&&entry.boundingClientRect.bottom>0){io.disconnect();return}}if(entry.isIntersecting){io.disconnect();if(matchMedia('(prefers-reduced-motion: reduce)').matches)return;let start;setShown(0);const animate=time=>{start??=time;const p=Math.min(1,(time-start)/750);setShown(Math.round(value*(1-(1-p)**3)));if(p<1)frame=requestAnimationFrame(animate)};frame=requestAnimationFrame(animate)}},{rootMargin:'-10% 0px -10% 0px'});io.observe(ref.current);return()=>{io.disconnect();cancelAnimationFrame(frame)}},[value]);
 return <div className="stat" ref={ref}><p className="number"><span className="reserve">{prefix}{value}{suffix}</span><span className="count">{prefix}{shown}{suffix}</span></p><p className="label">{label}</p></div>
}
export default function App(){
 const artwork=useRef(null),spot=useRef(null);const [active,setActive]=useState(false);
 function move(e){if(e.pointerType==='touch'||!matchMedia('(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)').matches)return;const r=artwork.current.getBoundingClientRect();spot.current.style.setProperty('--x',`${e.clientX-r.left}px`);spot.current.style.setProperty('--y',`${e.clientY-r.top}px`);setActive(true)}
 return <main><section id="scale" onPointerMove={move} onPointerLeave={()=>setActive(false)} aria-label="Cutline at a glance"><div className="band">
 <img loading="lazy" decoding="async" className="backdrop desktop" src="https://assets.21st.dev/42nd/studio/b41ce0a0b24c2d994687017314bdb5433a77423367f56d242946525c4a55a040/assets/scale-light.avif" alt=""/>
 <div className="mobile-backdrop" aria-hidden="true"><div className="mobile-top"><img loading="lazy" decoding="async" src="https://assets.21st.dev/42nd/studio/b41ce0a0b24c2d994687017314bdb5433a77423367f56d242946525c4a55a040/assets/scale-mobile.avif" alt=""/><Shimmer/></div><img loading="lazy" decoding="async" className="mobile-glow" src="https://assets.21st.dev/42nd/studio/b41ce0a0b24c2d994687017314bdb5433a77423367f56d242946525c4a55a040/assets/scale-mobile-glow.avif" alt=""/></div>
 <div className="container"><div className="tiles-slot"><div className="artwork" ref={artwork}>
 <img loading="lazy" decoding="async" className="tiles" src="https://assets.21st.dev/42nd/studio/b41ce0a0b24c2d994687017314bdb5433a77423367f56d242946525c4a55a040/assets/scale-tiles.avif" srcSet="https://assets.21st.dev/42nd/studio/b41ce0a0b24c2d994687017314bdb5433a77423367f56d242946525c4a55a040/assets/scale-tiles.avif 1080w, https://assets.21st.dev/42nd/studio/b41ce0a0b24c2d994687017314bdb5433a77423367f56d242946525c4a55a040/assets/scale-tiles@2x.avif 2160w" sizes="(min-width: 1264px) 1080px, calc(100vw - 48px)" alt=""/>
 <span className="torch" aria-hidden="true"><span ref={spot} className={`spot ${active?'on':''}`}/></span><Shimmer/>
 </div></div><div className="content"><h2>One of your pages <br/>is likely missing a direction</h2><div className="stats"><Stat value={12} label="Original studies"/><i/><Stat value={6} label="Direction families"/><i/><Stat value={5} label="Story purposes"/><i/><Stat value={14} label="MCP tools"/></div></div></div>
 </div></section></main>
}
