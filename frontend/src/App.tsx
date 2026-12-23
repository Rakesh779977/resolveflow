import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity, ArrowDownLeft, ArrowRight, Bot, BrainCircuit, Check, CheckCircle2,
  ChevronDown, CircleAlert, FileSearch, FileText, Globe2, Inbox,
  Layers3, LoaderCircle, Menu, Plus, RefreshCw, Search, ShieldCheck,
  Sparkles, Upload, X, Zap, LogOut,
} from 'lucide-react';
import { api, setCsrfToken } from './lib/api';
import type { AuthUser } from './lib/api';
import type { AppMeta, ResolveCase } from './types';

const agents = [
  { name: 'Intake Agent', label: 'Issue classification', icon: Inbox, color: 'violet' },
  { name: 'Document Intelligence', label: 'Evidence extraction', icon: FileSearch, color: 'blue' },
  { name: 'Policy Research', label: 'Source investigation', icon: Globe2, color: 'cyan' },
  { name: 'Evidence Auditor', label: 'Fact verification', icon: ShieldCheck, color: 'amber' },
  { name: 'Resolution Planner', label: 'Action strategy', icon: BrainCircuit, color: 'purple' },
  { name: 'Communication Writer', label: 'Draft generation', icon: FileText, color: 'green' },
];

function formatDate(value: string) {
  return new Intl.DateTimeFormat('en', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }).format(new Date(value));
}

function statusLabel(status: string) {
  return status.replaceAll('_', ' ');
}

function WorkspaceApp({ onLogout }: { onLogout: () => void }) {
  const [cases, setCases] = useState<ResolveCase[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [meta, setMeta] = useState<AppMeta | null>(null);
  const [health, setHealth] = useState<'checking' | 'online' | 'offline'>('checking');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [showCreate, setShowCreate] = useState(false);
  const [search, setSearch] = useState('');
  const [mobileMenu, setMobileMenu] = useState(false);

  const selectedCase = useMemo(() => cases.find((item) => item.id === selectedId) || null, [cases, selectedId]);

  const refresh = useCallback(async (keepSelection = true) => {
    setLoading(true);
    try {
      const [nextCases, appMeta] = await Promise.all([api.listCases(), api.meta()]);
      setCases(nextCases);
      setMeta(appMeta);
      setHealth('online');
      if (!keepSelection || !nextCases.some((item) => item.id === selectedId)) {
        setSelectedId(nextCases[0]?.id || null);
      }
      setError('');
    } catch (err) {
      setHealth('offline');
      setError(err instanceof Error ? err.message : 'Could not connect to API');
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  useEffect(() => { void refresh(false); }, []); // initial API bootstrap

  const selectCase = async (id: string) => {
    setSelectedId(id);
    try {
      const latest = await api.getCase(id);
      setCases((previous) => previous.map((item) => item.id === id ? latest : item));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load case');
    }
  };

  const handleSeed = async () => {
    setBusy('seed');
    try {
      const item = await api.seedDemo();
      await refresh(false);
      setSelectedId(item.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create sample case');
    } finally { setBusy(null); }
  };

  const handleAnalyze = async () => {
    if (!selectedCase) return;
    setBusy('analyze');
    try {
      const item = await api.analyze(selectedCase.id);
      setCases((previous) => previous.map((value) => value.id === item.id ? item : value));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Analysis failed');
    } finally { setBusy(null); }
  };

  const handleUpload = async (file?: File) => {
    if (!selectedCase || !file) return;
    setBusy('upload');
    try {
      await api.upload(selectedCase.id, file);
      const latest = await api.getCase(selectedCase.id);
      setCases((previous) => previous.map((item) => item.id === latest.id ? latest : item));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed');
    } finally { setBusy(null); }
  };

  const handleApproval = async (decision: 'approve' | 'request_changes' | 'reject') => {
    if (!selectedCase) return;
    setBusy(decision);
    try {
      const item = await api.approve(selectedCase.id, decision);
      setCases((previous) => previous.map((value) => value.id === item.id ? item : value));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save review');
    } finally { setBusy(null); }
  };

  const filteredCases = cases.filter((item) => `${item.title} ${item.category} ${item.status}`.toLowerCase().includes(search.toLowerCase()));
  const isAnalyzed = Boolean(selectedCase?.communication && Object.keys(selectedCase.communication).length);
  const evidenceScore = Number(selectedCase?.evidence?.evidence_score ?? 0);
  const completedAgents = selectedCase?.events.filter((event) => agents.some((agent) => agent.name === event.agent)).length || 0;

  return (
    <div className="app-shell">
      <aside className={`sidebar ${mobileMenu ? 'sidebar-open' : ''}`}>
        <div className="brand-row">
          <div className="brand-mark"><Sparkles size={19} /></div>
          <div><div className="brand-name">resolve<span>flow</span></div><div className="brand-caption">INTELLIGENCE WORKSPACE</div></div>
          <button className="icon-button mobile-close" onClick={() => setMobileMenu(false)} aria-label="Close menu"><X size={18} /></button>
        </div>

        <div className="workspace-switch"><div className="workspace-avatar">R</div><div className="workspace-copy"><strong>Personal workspace</strong><span>Free workspace</span></div><ChevronDown size={15} className="muted" /></div>

        <div className="nav-label">WORKSPACE</div>
        <button className="nav-item active"><Layers3 size={17} />Case workspace<span className="nav-count">{cases.length}</span></button>
        <button className="nav-item" onClick={() => setShowCreate(true)}><Plus size={17} />New resolution</button>
        <div className="nav-label nav-label-gap">YOUR CASES</div>
        <div className="case-mini-list">
          {cases.slice(0, 5).map((item) => (
            <button key={item.id} className={`case-mini ${selectedId === item.id ? 'selected' : ''}`} onClick={() => void selectCase(item.id)}>
              <span className={`case-dot ${item.status === 'approved' ? 'dot-green' : item.status === 'awaiting_approval' ? 'dot-amber' : ''}`} />
              <span>{item.title}</span>
            </button>
          ))}
          {!cases.length && <div className="sidebar-empty">Your cases will appear here.</div>}
        </div>

        <div className="sidebar-bottom">
          <div className="plan-card"><div className="plan-icon"><Zap size={15} /></div><div><strong>Agentic resolution</strong><p>Six specialists, one workflow.</p></div></div>
          <div className="profile-row"><div className="profile-avatar">RC</div><div className="profile-copy"><strong>Your workspace</strong><span>Local development</span></div><button className="icon-button" title="Refresh" onClick={() => void refresh()}><RefreshCw size={15} /></button><button className="icon-button" title="Sign out" onClick={onLogout}><LogOut size={15} /></button></div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="topbar-left"><button className="icon-button menu-trigger" onClick={() => setMobileMenu(true)} aria-label="Open menu"><Menu size={19} /></button><span className="breadcrumb">Workspace</span><span className="crumb-sep">/</span><strong>{selectedCase ? selectedCase.title : 'Overview'}</strong></div>
          <div className="topbar-right"><div className={`api-status ${health}`}><span className="status-pulse" />{health === 'online' ? 'API connected' : health === 'checking' ? 'Connecting' : 'API offline'}</div><button className="icon-button" onClick={() => void refresh()} title="Refresh workspace"><RefreshCw size={17} /></button><div className="top-avatar">RC</div></div>
        </header>

        <div className="content-wrap">
          <section className="page-heading">
            <div><div className="eyebrow"><span className="eyebrow-line" />AI-POWERED CASE RESOLUTION</div><h1>Resolve the issue.<br /><span>Not just the inbox.</span></h1><p className="heading-copy">A coordinated team of AI specialists investigates your case, audits evidence and prepares the next best action — with you in control.</p></div>
            <div className="heading-actions"><button className="button-secondary" onClick={() => void handleSeed()} disabled={busy !== null}><Sparkles size={16} />{busy === 'seed' ? 'Creating…' : 'Load sample case'}</button><button className="button-primary" onClick={() => setShowCreate(true)}><Plus size={17} />New case</button></div>
          </section>

          {meta && <div className="mode-banner"><div className="mode-light"><Activity size={15} /></div><div><strong>{meta.demo_mode ? 'Demo intelligence mode' : `${meta.llm_provider} model connected`}</strong><span>{meta.demo_mode ? 'Explore the workflow without API keys. Add a Gemini or OpenAI key to enable real model reasoning.' : `Embeddings: ${meta.embedding_provider} · Web research: ${meta.web_research_enabled ? 'connected' : 'not connected'}`}</span></div><span className={`mode-chip ${meta.demo_mode ? 'chip-demo' : 'chip-live'}`}>{meta.demo_mode ? 'DEMO' : 'LIVE AI'}</span></div>}
          {error && <div className="error-banner"><CircleAlert size={16} /><span>{error}</span><button onClick={() => setError('')}><X size={15} /></button></div>}

          <section className="stat-grid">
            <Stat icon={<Inbox size={17} />} label="Active cases" value={String(cases.filter((item) => !['approved', 'closed'].includes(item.status)).length).padStart(2, '0')} foot="Across your workspace" tone="violet" />
            <Stat icon={<Bot size={17} />} label="Agent runs" value={String(cases.reduce((sum, item) => sum + item.events.filter((event) => agents.some((agent) => agent.name === event.agent)).length, 0)).padStart(2, '0')} foot="Specialist executions" tone="blue" />
            <Stat icon={<FileSearch size={17} />} label="Evidence files" value={String(cases.reduce((sum, item) => sum + item.documents.length, 0)).padStart(2, '0')} foot="Documents indexed" tone="cyan" />
            <Stat icon={<ShieldCheck size={17} />} label="Awaiting review" value={String(cases.filter((item) => item.approval_status === 'pending').length).padStart(2, '0')} foot="Human approval required" tone="amber" />
          </section>

          <div className="workspace-grid">
            <section className="panel cases-panel">
              <div className="panel-header"><div><div className="panel-kicker">YOUR WORK</div><h2>Case workspace <span className="count-pill">{cases.length}</span></h2></div><button className="text-button" onClick={() => setShowCreate(true)}>Create case <ArrowRight size={14} /></button></div>
              <div className="case-toolbar"><div className="search-box"><Search size={15} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search cases…" /></div><span className="sort-label">RECENTLY UPDATED <ChevronDown size={13} /></span></div>
              {loading ? <div className="loading-state"><LoaderCircle className="spin" size={22} />Loading cases…</div> : filteredCases.length ? <div className="case-list">{filteredCases.map((item) => <CaseRow key={item.id} item={item} selected={item.id === selectedId} onClick={() => void selectCase(item.id)} />)}</div> : <EmptyCases onCreate={() => setShowCreate(true)} onDemo={() => void handleSeed()} />}
            </section>

            <section className="panel selected-panel">
              {selectedCase ? <>
                <div className="selected-header"><div><div className="panel-kicker">CASE OVERVIEW</div><h2>{selectedCase.title}</h2><div className="case-meta"><span className="category-tag">{selectedCase.category}</span><span>Created {formatDate(selectedCase.created_at)}</span></div></div><StatusPill status={selectedCase.status} /></div>
                <div className="selected-description">{selectedCase.description}</div>
                <div className="section-divider" />
                <div className="subsection-heading"><div><h3>Agent workflow</h3><p>Specialists collaborate to build a defensible resolution.</p></div><span className="agent-progress">{completedAgents}/6</span></div>
                <div className="agent-list">{agents.map((agent, index) => {
                  const event = selectedCase.events.find((entry) => entry.agent === agent.name);
                  const Icon = agent.icon;
                  return <div className={`agent-row ${event ? 'agent-done' : ''}`} key={agent.name}><div className={`agent-icon ${agent.color}`}><Icon size={16} /></div><div className="agent-copy"><strong>{agent.name}</strong><span>{agent.label}</span></div><div className="agent-state">{event ? <><CheckCircle2 size={15} /><span>Complete</span></> : <span className="queued">Ready</span>}</div><div className="agent-index">0{index + 1}</div></div>;
                })}</div>
                <div className="selected-footer"><div className="footer-hint"><div className="hint-icon"><BrainCircuit size={16} /></div><span>{isAnalyzed ? 'Analysis is ready. Review the evidence and draft below.' : 'Run the workflow to investigate this case with your AI team.'}</span></div><button className="button-primary run-button" onClick={() => void handleAnalyze()} disabled={busy !== null || (isAnalyzed && selectedCase.approval_status !== 'changes_requested')}>{busy === 'analyze' ? <><LoaderCircle className="spin" size={16} />Analyzing…</> : isAnalyzed && selectedCase.approval_status !== 'changes_requested' ? <><Check size={16} />Analysis complete</> : <><Sparkles size={16} />{selectedCase.approval_status === 'changes_requested' ? 'Re-run analysis' : 'Run AI analysis'}</>}</button></div>
              </> : <div className="no-selection"><div className="empty-orb"><Layers3 size={25} /></div><h3>Your next resolution starts here</h3><p>Select a case from your workspace or create a new one to begin.</p><button className="button-primary" onClick={() => setShowCreate(true)}><Plus size={16} />Create your first case</button></div>}
            </section>
          </div>

          {selectedCase && isAnalyzed && <section className="results-section">
            <div className="results-title"><div><div className="panel-kicker">INVESTIGATION OUTPUT</div><h2>Resolution intelligence</h2><p>Evidence, research and recommended next steps for this case.</p></div><span className={`mode-chip ${selectedCase.analysis_mode === 'llm' ? 'chip-live' : 'chip-demo'}`}>{selectedCase.analysis_mode === 'llm' ? 'MODEL-GENERATED' : 'DEMO ANALYSIS'}</span></div>
            <div className="result-grid">
              <div className="panel result-card evidence-card"><div className="result-card-head"><div className="result-icon amber"><ShieldCheck size={17} /></div><div><h3>Evidence readiness</h3><span>Auditor assessment</span></div></div><div className="score-line"><strong>{evidenceScore}<small>/100</small></strong><span>{String(selectedCase.evidence.readiness || 'review').replaceAll('_', ' ')}</span></div><div className="score-track"><div style={{ width: `${Math.max(0, Math.min(100, evidenceScore))}%` }} /></div><div className="mini-label">MISSING OR UNVERIFIED</div><ul className="compact-list">{(Array.isArray(selectedCase.evidence.missing_evidence) ? selectedCase.evidence.missing_evidence : []).slice(0, 4).map((value, index) => <li key={index}><CircleAlert size={13} />{String(value)}</li>)}</ul></div>
              <div className="panel result-card plan-card-result"><div className="result-card-head"><div className="result-icon violet"><BrainCircuit size={17} /></div><div><h3>Recommended strategy</h3><span>Resolution planner</span></div></div><p className="strategy-copy">{String(selectedCase.plan.strategy || 'No strategy available yet.')}</p><div className="mini-label">NEXT STEPS</div><ol className="steps-list">{(Array.isArray(selectedCase.plan.steps) ? selectedCase.plan.steps : []).slice(0, 3).map((step, index) => <li key={index}><span>{index + 1}</span><div><strong>{String((step as Record<string, unknown>).title || '')}</strong><p>{String((step as Record<string, unknown>).description || '')}</p></div></li>)}</ol></div>
              <div className="panel result-card research-card"><div className="result-card-head"><div className="result-icon cyan"><Globe2 size={17} /></div><div><h3>Research findings</h3><span>Policy research agent</span></div></div><div className="research-state">{String(selectedCase.research.research_status || 'not configured').replaceAll('_', ' ')}</div>{(Array.isArray(selectedCase.research.findings) ? selectedCase.research.findings : []).length ? <ul className="source-list">{(selectedCase.research.findings as Array<Record<string, unknown>>).slice(0, 4).map((item, index) => <li key={index}><a href={String(item.url || '#')} target="_blank" rel="noreferrer">{String(item.source_title || item.claim || 'Source')} <ArrowDownLeft size={12} /></a><p>{String(item.excerpt || item.claim || '')}</p></li>)}</ul> : <p className="muted-copy">No verified public sources were returned. Connect Tavily to enable live web research; do not treat demo suggestions as policy findings.</p>}</div>
            </div>
            <div className="panel draft-panel"><div className="draft-top"><div className="result-card-head"><div className="result-icon green"><FileText size={17} /></div><div><h3>Support communication draft</h3><span>Prepared by Communication Writer · Not sent</span></div></div><StatusPill status={selectedCase.approval_status} /></div><div className="draft-subject"><span>SUBJECT</span><strong>{String(selectedCase.communication.subject || '')}</strong></div><pre className="draft-body">{String(selectedCase.communication.body || '')}</pre><div className="approval-bar"><div><strong>Human review required</strong><span>ResolveFlow will not send messages or contact third parties automatically.</span></div><div className="approval-actions"><button className="button-secondary" onClick={() => void handleApproval('request_changes')} disabled={busy !== null}>Request changes</button><button className="button-primary approve-button" onClick={() => void handleApproval('approve')} disabled={busy !== null || selectedCase.approval_status === 'approved_by_user'}>{busy === 'approve' ? 'Saving…' : selectedCase.approval_status === 'approved_by_user' ? <><Check size={15} />Approved</> : <><CheckCircle2 size={15} />Approve draft</>}</button></div></div></div>
          </section>}

          <footer className="app-footer"><span>RESOLVEFLOW <b>·</b> AGENTIC CASE RESOLUTION</span><span><span className="footer-dot" />All external actions require your approval</span></footer>
        </div>
      </main>
      {showCreate && <CreateCaseModal onClose={() => setShowCreate(false)} onCreate={async (data) => { const item = await api.createCase(data); setShowCreate(false); await refresh(false); setSelectedId(item.id); }} />}
      {selectedCase && <input id="hidden-upload" type="file" accept=".pdf,.docx,.txt,.md,.csv,.png,.jpg,.jpeg,.webp" hidden onChange={(event) => void handleUpload(event.target.files?.[0])} />}
      {selectedCase && <button className="floating-upload" onClick={() => document.getElementById('hidden-upload')?.click()} title="Upload evidence" disabled={busy !== null}><Upload size={16} />{busy === 'upload' ? 'Uploading…' : 'Add evidence'}</button>}
    </div>
  );
}

function Stat({ icon, label, value, foot, tone }: { icon: React.ReactNode; label: string; value: string; foot: string; tone: string }) {
  return <div className="stat-card"><div className={`stat-icon ${tone}`}>{icon}</div><div className="stat-label">{label}</div><div className="stat-value">{value}</div><div className="stat-foot">{foot}</div></div>;
}

function StatusPill({ status }: { status: string }) {
  const tone = ['approved', 'completed'].includes(status) || status === 'approved_by_user' ? 'green' : ['awaiting_approval', 'pending', 'needs_revision'].includes(status) ? 'amber' : status === 'closed' ? 'neutral' : 'blue';
  return <span className={`status-pill ${tone}`}><span />{statusLabel(status)}</span>;
}

function CaseRow({ item, selected, onClick }: { item: ResolveCase; selected: boolean; onClick: () => void }) {
  return <button className={`case-row ${selected ? 'case-row-selected' : ''}`} onClick={onClick}><div className="case-row-icon"><FileText size={17} /></div><div className="case-row-main"><strong>{item.title}</strong><div><span className="category-tag">{item.category}</span><span>{item.documents.length} files</span><span>{formatDate(item.updated_at)}</span></div></div><div className="case-row-status"><StatusPill status={item.status} /></div><ArrowRight className="case-arrow" size={16} /></button>;
}

function EmptyCases({ onCreate, onDemo }: { onCreate: () => void; onDemo: () => void }) {
  return <div className="empty-state"><div className="empty-illustration"><div className="empty-ring ring-one" /><div className="empty-ring ring-two" /><div className="empty-center"><Bot size={27} /></div><span className="orbit orbit-a"><Sparkles size={13} /></span><span className="orbit orbit-b"><FileSearch size={13} /></span></div><h3>No cases yet</h3><p>Create a case or load a sample to see the specialist workflow in action.</p><div className="empty-actions"><button className="button-primary" onClick={onCreate}><Plus size={16} />Create a case</button><button className="button-secondary" onClick={onDemo}><Sparkles size={15} />Load sample</button></div></div>;
}

function CreateCaseModal({ onClose, onCreate }: { onClose: () => void; onCreate: (data: { title: string; category: string; description: string; requested_outcome: string }) => Promise<void> }) {
  const [title, setTitle] = useState('');
  const [category, setCategory] = useState('delivery');
  const [description, setDescription] = useState('');
  const [outcome, setOutcome] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true); setError('');
    try { await onCreate({ title, category, description, requested_outcome: outcome }); }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not create case'); }
    finally { setSaving(false); }
  };
  return <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}><form className="create-modal" onSubmit={(event) => void submit(event)}><div className="modal-heading"><div><div className="panel-kicker">NEW WORKFLOW</div><h2>Create a resolution case</h2><p>Give your agents the context they need to investigate.</p></div><button type="button" className="icon-button" onClick={onClose}><X size={18} /></button></div><label>Case title<input required minLength={3} value={title} onChange={(event) => setTitle(event.target.value)} placeholder="e.g. Refund not received for cancelled order" /></label><label>Issue category<select value={category} onChange={(event) => setCategory(event.target.value)}><option value="delivery">Delivery issue</option><option value="refund">Refund / return</option><option value="billing">Billing dispute</option><option value="warranty">Warranty claim</option><option value="booking">Booking / cancellation</option><option value="service">Service complaint</option><option value="other">Other</option></select></label><label>What happened?<textarea required minLength={10} rows={5} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="Describe the timeline, what you expected, what happened and any communication so far…" /></label><label>What outcome are you looking for?<input value={outcome} onChange={(event) => setOutcome(event.target.value)} placeholder="e.g. Refund, replacement or written explanation" /></label>{error && <div className="form-error">{error}</div>}<div className="modal-actions"><button type="button" className="button-secondary" onClick={onClose}>Cancel</button><button className="button-primary" disabled={saving}>{saving ? <><LoaderCircle className="spin" size={16} />Creating…</> : <>Create case <ArrowRight size={16} /></>}</button></div></form></div>;
}



function App() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [checking, setChecking] = useState(true);
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [authError, setAuthError] = useState('');

  useEffect(() => {
    let active = true;
    api.me()
      .then((result) => {
        if (!active) return;
        setCsrfToken(result.csrf_token);
        setUser(result.user);
      })
      .catch(() => { if (active) setUser(null); })
      .finally(() => { if (active) setChecking(false); });
    return () => { active = false; };
  }, []);

  const submitAuth = async (data: { name?: string; email: string; password: string }) => {
    setAuthError('');
    try {
      const result = mode === 'register'
        ? await api.register({ name: data.name || '', email: data.email, password: data.password })
        : await api.login({ email: data.email, password: data.password });
      setCsrfToken(result.csrf_token);
      setUser(result.user);
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : 'Authentication failed');
    }
  };

  const logout = async () => {
    try { await api.logout(); }
    finally { setCsrfToken(''); setUser(null); setMode('login'); }
  };

  if (checking) return <div className="auth-screen"><div className="auth-card"><div className="brand-mark"><Sparkles size={19} /></div><p>Loading your secure workspace…</p></div></div>;
  if (user) return <WorkspaceApp onLogout={() => void logout()} />;
  return <AuthScreen mode={mode} onModeChange={(next) => { setMode(next); setAuthError(''); }} onSubmit={submitAuth} error={authError} />;
}

function AuthScreen({
  mode, onModeChange, onSubmit, error,
}: {
  mode: 'login' | 'register';
  onModeChange: (mode: 'login' | 'register') => void;
  onSubmit: (data: { name?: string; email: string; password: string }) => Promise<void>;
  error: string;
}) {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setSubmitting(true);
    try { await onSubmit({ name, email, password }); }
    finally { setSubmitting(false); }
  };
  return (
    <main className="auth-screen">
      <form className="auth-card" onSubmit={(event) => void submit(event)}>
        <div className="auth-brand"><div className="brand-mark"><Sparkles size={19} /></div><div className="brand-name">resolve<span>flow</span></div></div>
        <div className="panel-kicker">SECURE CASE WORKSPACE</div>
        <h1>{mode === 'login' ? 'Welcome back.' : 'Create your workspace.'}</h1>
        <p className="auth-copy">{mode === 'login' ? 'Sign in to access your cases, evidence and resolution workflows.' : 'Create an account to securely manage your cases and documents.'}</p>
        {mode === 'register' && <label>Your name<input autoComplete="name" minLength={2} maxLength={120} required value={name} onChange={(event) => setName(event.target.value)} placeholder="Full name" /></label>}
        <label>Email address<input autoComplete="email" type="email" required value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" /></label>
        <label>Password<input autoComplete={mode === 'login' ? 'current-password' : 'new-password'} type="password" minLength={mode === 'register' ? 10 : 1} maxLength={128} required value={password} onChange={(event) => setPassword(event.target.value)} placeholder={mode === 'register' ? 'At least 10 characters' : 'Your password'} /></label>
        {error && <div className="form-error">{error}</div>}
        <button className="button-primary auth-submit" disabled={submitting}>{submitting ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'} <ArrowRight size={16} /></button>
        <p className="auth-switch">{mode === 'login' ? 'New to ResolveFlow?' : 'Already have an account?'} <button type="button" onClick={() => onModeChange(mode === 'login' ? 'register' : 'login')}>{mode === 'login' ? 'Create an account' : 'Sign in'}</button></p>
      </form>
    </main>
  );
}

export default App;
