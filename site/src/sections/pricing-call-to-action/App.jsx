const rays = [
  [1127.374,54.466],[1074.088,53.282],[1020.798,53.282],[967.508,53.282],[916.748,53.282],
  [862.104,54.466],[808.838,53.282],[755.568,53.282],[702.268,53.282],[648.838,53.282],
  [594.374,54.466],[541.088,53.282],[487.798,53.282],[434.528,53.282],[381.088,53.282],
  [326.614,54.466],[273.328,53.282],[220.048,53.282],[166.768,53.282],[113.328,53.282],
  [60.054,54.466],[6.758,53.282],[-47.218,53.448],[-99.792,53.282],[-153.232,53.282]
];

function PricingChart() {
  return <>
    <div className="chart-frame" aria-hidden="true">
      <div className="chart-wave">
        <div className="glow-a-position"><div className="glow-a-transform"><div className="glow-a-size"><div className="glow-a-inset"><img loading="lazy" decoding="async" src="https://assets.21st.dev/42nd/studio/10ffeba1a0ccbb66b5595f2891b66f6d7aecb9f1fcfbac4c2ec45ee0551b6ae9/assets/glow-a.svg" alt="" /></div></div></div></div>
        <div className="glow-b-position"><div className="glow-b-transform"><div className="glow-b-size"><div className="glow-b-inset"><img loading="lazy" decoding="async" src="https://assets.21st.dev/42nd/studio/10ffeba1a0ccbb66b5595f2891b66f6d7aecb9f1fcfbac4c2ec45ee0551b6ae9/assets/glow-b.svg" alt="" /></div></div></div></div>
      </div>
    </div>
    <div className="chart-rays" aria-hidden="true">{rays.map(([right,width],i)=><span key={i} style={{right,width}} />)}</div>
    <div className="chart-sky" aria-hidden="true" />
    <div className="chart-frame" aria-hidden="true">
      <img loading="lazy" decoding="async" className="chart-line" src="https://assets.21st.dev/42nd/studio/10ffeba1a0ccbb66b5595f2891b66f6d7aecb9f1fcfbac4c2ec45ee0551b6ae9/assets/line.svg" alt="" />
      <div className="chart-dot"><div className="dot-glow"/><img loading="lazy" decoding="async" src="https://assets.21st.dev/42nd/studio/10ffeba1a0ccbb66b5595f2891b66f6d7aecb9f1fcfbac4c2ec45ee0551b6ae9/assets/dot.svg" alt="" /></div>
    </div>
  </>;
}

export default function App() {
  return <main>
    <section id="pricing-cta" aria-labelledby="pricing-heading">
      <div className="pricing-card">
        <PricingChart />
        <div className="pricing-content">
          <div className="pricing-copy">
            <h2 id="pricing-heading">Free while you learn.<br className="desktop-break"/>Free after you ship.</h2>
            <p className="description">Studies, motion compiler, exports and<br className="desktop-break"/> browser review, all included. No tiers.</p>
          </div>
          <div className="pricing-actions">
            <div className="buttons">
              <a className="button button-demo" href="demo/studies.html">Open the studio</a>
              <span className="glass"><span className="glass-halo" aria-hidden="true"/><a className="button button-start" href="docs/quickstart.html">Read the quick start</a></span>
            </div>
            <p className="fine-print">Apache-2.0. No account. No API key required. <a href="https://github.com/RavaniRoshan/cutline">GitHub</a></p>
          </div>
        </div>
      </div>
    </section>
  </main>;
}
