import React from 'react';
import './style.css';

const integrations = [
  {name:'Claude Code',src:'data:image/svg+xml,%3Csvg%20xmlns%3D%27http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%27%20viewBox%3D%270%200%20200%2044%27%3E%3Ctext%20x%3D%27100%27%20y%3D%2730%27%20font-family%3D%27Arial%2C%20sans-serif%27%20font-size%3D%2720%27%20font-weight%3D%27bold%27%20fill%3D%27%23FFF7ED%27%20text-anchor%3D%27middle%27%3EClaude%20Code%3C%2Ftext%3E%3C%2Fsvg%3E',width:70,glow:'#d55e1e'},
  {name:'Codex',src:'data:image/svg+xml,%3Csvg%20xmlns%3D%27http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%27%20viewBox%3D%270%200%20200%2044%27%3E%3Ctext%20x%3D%27100%27%20y%3D%2730%27%20font-family%3D%27Arial%2C%20sans-serif%27%20font-size%3D%2720%27%20font-weight%3D%27bold%27%20fill%3D%27%23FFF7ED%27%20text-anchor%3D%27middle%27%3ECodex%3C%2Ftext%3E%3C%2Fsvg%3E',width:53,glow:'#d55e1e',halo:true},
  {name:'MCP clients',src:'data:image/svg+xml,%3Csvg%20xmlns%3D%27http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%27%20viewBox%3D%270%200%20200%2044%27%3E%3Ctext%20x%3D%27100%27%20y%3D%2730%27%20font-family%3D%27Arial%2C%20sans-serif%27%20font-size%3D%2720%27%20font-weight%3D%27bold%27%20fill%3D%27%23FFF7ED%27%20text-anchor%3D%27middle%27%3EMCP%20clients%3C%2Ftext%3E%3C%2Fsvg%3E',width:89,glow:'#d55e1e'},
  {name:'Python CLI',src:'data:image/svg+xml,%3Csvg%20xmlns%3D%27http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%27%20viewBox%3D%270%200%20200%2044%27%3E%3Ctext%20x%3D%27100%27%20y%3D%2730%27%20font-family%3D%27Arial%2C%20sans-serif%27%20font-size%3D%2720%27%20font-weight%3D%27bold%27%20fill%3D%27%23FFF7ED%27%20text-anchor%3D%27middle%27%3EPython%20CLI%3C%2Ftext%3E%3C%2Fsvg%3E',width:73,glow:'#d55e1e'},
  {name:'TypeScript',src:'data:image/svg+xml,%3Csvg%20xmlns%3D%27http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%27%20viewBox%3D%270%200%20200%2044%27%3E%3Ctext%20x%3D%27100%27%20y%3D%2730%27%20font-family%3D%27Arial%2C%20sans-serif%27%20font-size%3D%2720%27%20font-weight%3D%27bold%27%20fill%3D%27%23FFF7ED%27%20text-anchor%3D%27middle%27%3ETypeScript%3C%2Ftext%3E%3C%2Fsvg%3E',width:63,glow:'#d55e1e'},
  {name:'Markdown',src:'data:image/svg+xml,%3Csvg%20xmlns%3D%27http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%27%20viewBox%3D%270%200%20200%2044%27%3E%3Ctext%20x%3D%27100%27%20y%3D%2730%27%20font-family%3D%27Arial%2C%20sans-serif%27%20font-size%3D%2720%27%20font-weight%3D%27bold%27%20fill%3D%27%23FFF7ED%27%20text-anchor%3D%27middle%27%3EMarkdown%3C%2Ftext%3E%3C%2Fsvg%3E',width:93,glow:'#d55e1e'},
  {name:'CSS tokens',src:'data:image/svg+xml,%3Csvg%20xmlns%3D%27http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%27%20viewBox%3D%270%200%20200%2044%27%3E%3Ctext%20x%3D%27100%27%20y%3D%2730%27%20font-family%3D%27Arial%2C%20sans-serif%27%20font-size%3D%2720%27%20font-weight%3D%27bold%27%20fill%3D%27%23FFF7ED%27%20text-anchor%3D%27middle%27%3ECSS%20tokens%3C%2Ftext%3E%3C%2Fsvg%3E',width:75,glow:'#d55e1e'},
  {name:'JSON timeline',src:'data:image/svg+xml,%3Csvg%20xmlns%3D%27http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%27%20viewBox%3D%270%200%20200%2044%27%3E%3Ctext%20x%3D%27100%27%20y%3D%2730%27%20font-family%3D%27Arial%2C%20sans-serif%27%20font-size%3D%2720%27%20font-weight%3D%27bold%27%20fill%3D%27%23FFF7ED%27%20text-anchor%3D%27middle%27%3EJSON%20timeline%3C%2Ftext%3E%3C%2Fsvg%3E',width:70,glow:'#d55e1e'},
  {name:'HTML preview',src:'data:image/svg+xml,%3Csvg%20xmlns%3D%27http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%27%20viewBox%3D%270%200%20200%2044%27%3E%3Ctext%20x%3D%27100%27%20y%3D%2730%27%20font-family%3D%27Arial%2C%20sans-serif%27%20font-size%3D%2720%27%20font-weight%3D%27bold%27%20fill%3D%27%23FFF7ED%27%20text-anchor%3D%27middle%27%3EHTML%20preview%3C%2Ftext%3E%3C%2Fsvg%3E',width:53,glow:'#d55e1e',halo:true},
  {name:'Git',src:'data:image/svg+xml,%3Csvg%20xmlns%3D%27http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%27%20viewBox%3D%270%200%20200%2044%27%3E%3Ctext%20x%3D%27100%27%20y%3D%2730%27%20font-family%3D%27Arial%2C%20sans-serif%27%20font-size%3D%2720%27%20font-weight%3D%27bold%27%20fill%3D%27%23FFF7ED%27%20text-anchor%3D%27middle%27%3EGit%3C%2Ftext%3E%3C%2Fsvg%3E',width:72,glow:'#d55e1e'},
  {name:'Local files',src:'data:image/svg+xml,%3Csvg%20xmlns%3D%27http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%27%20viewBox%3D%270%200%20200%2044%27%3E%3Ctext%20x%3D%27100%27%20y%3D%2730%27%20font-family%3D%27Arial%2C%20sans-serif%27%20font-size%3D%2720%27%20font-weight%3D%27bold%27%20fill%3D%27%23FFF7ED%27%20text-anchor%3D%27middle%27%3ELocal%20files%3C%2Ftext%3E%3C%2Fsvg%3E',width:79,glow:'#d55e1e'},
];
function IntegrationTile({item,duplicate}) {
  return <li className="wall-tile" aria-hidden={duplicate||undefined} style={{'--tile-glow':item.glow}}>
    <span className="tile-halo" />
    <span className="tile-lift"><span className="tile-ink"/><span className="tile-core"/>
      <img loading="lazy" decoding="async" src={item.src} alt="" className={item.halo?'logo-halo':''} style={{width:`${item.width/146*100}%`}}/>
    </span>
    <span className="tile-pill">{item.name}</span>
  </li>;
}
export default function App(){
 return <main><section id="integrations" aria-labelledby="integrations-heading"><div className="container">
   <div className="heading-block"><div className="intro"><div className="title"><p className="eyebrow">Works with</p><h2 id="integrations-heading">Your agent,<br/> powered with art direction</h2></div>
   <div className="subtitle"><p>Fourteen MCP tools and a CLI your coding agent can call from any MCP client — local-first, no account.</p><a href="docs/mcp.html">Read the <span>MCP reference<svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><path className="arrow-line" d="M0 5h7"/><path className="arrow-tip" d="M1 1l4 4-4 4"/></svg></span></a></div></div></div>
   <div className="wall"><ul className="wall-lane">{[0,1].flatMap(copy=>integrations.map(item=><IntegrationTile key={`${copy}-${item.name}`} item={item} duplicate={copy===1}/>))}</ul><span className="fade left"/><span className="fade right"/></div>
 </div></section></main>
}
