import React, { useState } from 'react';
import { Button as SpaceButton } from '@/components/spaceui/button-squircle';
import { GlassButton } from '@/components/spaceui/glass-button';
import { Dialog, DialogTrigger, DialogPortal, DialogBackdrop, DialogViewport, DialogPopup, DialogHeader, DialogTitle, DialogDescription, DialogPanel, DialogClose } from '@/components/ui/dialog';

const INSTALLS = [
  ['Claude Code', 'claude mcp add --transport stdio cutline -- cutline serve --stdio'],
  ['Codex', 'codex mcp add cutline -- cutline serve --stdio'],
  ['Offline demo', 'uv run cutline demo --fixture backstop --offline'],
];

function CopyRow({ label, command }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(command); } catch { /* clipboard unavailable */ }
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: '10px', padding: '12px 0', borderTop: '1px solid #e9d8c3' }}>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontWeight: 700, fontSize: '13px', letterSpacing: '.02em' }}>{label}</div>
        <code style={{ display: 'block', overflowX: 'auto', whiteSpace: 'nowrap', fontFamily: "'IBM Plex Mono', monospace", fontSize: '12.5px', color: '#7a2d12' }}>{command}</code>
      </div>
      <SpaceButton variant="outline" size="sm" onClick={copy}>{copied ? 'Copied ✓' : 'Copy'}</SpaceButton>
    </div>
  );
}

export default function InstallDialog() {
  return (
    <Dialog>
      <DialogTrigger render={<GlassButton size="lg">Install Cutline</GlassButton>} />
      <DialogPortal>
        <DialogBackdrop />
        <DialogViewport>
          <DialogPopup>
            <DialogHeader>
              <DialogTitle>Install Cutline</DialogTitle>
              <DialogDescription>Register the MCP server with your coding agent, or run the offline demo. No account, no API key.</DialogDescription>
            </DialogHeader>
            <DialogPanel>
              {INSTALLS.map(([label, command]) => <CopyRow key={label} label={label} command={command} />)}
            </DialogPanel>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', paddingTop: '14px' }}>
              <DialogClose render={<SpaceButton variant="primary" size="sm">Done</SpaceButton>} />
            </div>
          </DialogPopup>
        </DialogViewport>
      </DialogPortal>
    </Dialog>
  );
}
