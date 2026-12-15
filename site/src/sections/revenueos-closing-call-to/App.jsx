import React, { lazy, Suspense } from 'react';
import { Button as SpaceButton } from '@/components/spaceui/button-squircle';
import { GlassButton } from '@/components/spaceui/glass-button';

const InstallDialog = lazy(() => import('./InstallDialog.jsx'));

function BrandTile() {
  return <span className="brand-tile" aria-hidden="true"><svg viewBox="0 0 32 32" fill="none"><rect x="5" y="14" width="8" height="3.4" rx="1.7" fill="currentColor"/><rect x="19" y="14" width="9" height="3.4" rx="1.7" fill="currentColor"/><path d="M21 5L11 27" stroke="currentColor" stroke-width="3.2" stroke-linecap="round" fill="none"/></svg></span>;
}

function AnimatedRing() {
  return <div className="ring-art" aria-hidden="true">
    <img loading="lazy" decoding="async" className="plate-ring centered" src="https://assets.21st.dev/42nd/studio/b893547474fd3e727e829905b0e017b558caa569b57e35f93aa5a428d6046aed/assets/plate-ring.svg" alt="" draggable="false"/>
    <img loading="lazy" decoding="async" className="ring-ticks centered" src="https://assets.21st.dev/42nd/studio/b893547474fd3e727e829905b0e017b558caa569b57e35f93aa5a428d6046aed/assets/plate-ring-ticks@1x.avif" alt="" draggable="false"/>
    <div className="ring-stage centered">
      <div className="light-band"><div className="light-band-inner"><img loading="lazy" decoding="async" className="lit-ticks" src="https://assets.21st.dev/42nd/studio/b893547474fd3e727e829905b0e017b558caa569b57e35f93aa5a428d6046aed/assets/plate-ring-ticks-lit@1x.avif" alt="" draggable="false"/></div></div>
      <div className="light-band"><div className="light-band-inner"><img loading="lazy" decoding="async" className="plate-ring-lit centered" src="https://assets.21st.dev/42nd/studio/b893547474fd3e727e829905b0e017b558caa569b57e35f93aa5a428d6046aed/assets/plate-ring-lit.svg" alt="" draggable="false"/></div></div>
    </div>
  </div>;
}

export default function App() {
  return <main><section id="banner" aria-labelledby="cta-heading"><div className="cta-band">
    <div className="glow" aria-hidden="true"><img loading="lazy" decoding="async" src="https://assets.21st.dev/42nd/studio/b893547474fd3e727e829905b0e017b558caa569b57e35f93aa5a428d6046aed/assets/cta-glow.avif" alt="" draggable="false"/><div className="glow-fade"/></div>
    <div className="container"><div className="cta-card">
      <AnimatedRing/>
      <div className="cta-content">
        <BrandTile/>
        <div className="cta-copy"><h2 id="cta-heading">Your art director in one brief</h2><p>Install Cutline and give your agent a direction today.<br/> Never ship a page you have not seen twice.</p></div>
        <div className="cta-actions"><SpaceButton variant="primary" size="lg" render={<a href="demo/studies.html">Try the demo</a>} /><Suspense fallback={<GlassButton size="lg" disabled>Install Cutline</GlassButton>}><InstallDialog /></Suspense></div>
      </div>
    </div></div>
  </div></section></main>;
}
