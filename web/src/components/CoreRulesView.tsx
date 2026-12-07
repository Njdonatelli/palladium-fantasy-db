import { useEffect, useState } from 'react';
import { BookMarked, Calculator, Check, Copy, Dices, RefreshCw } from 'lucide-react';
import { fetchEntities } from '../api/client';
import type {
  CompendiumEntity,
  EditionFilter,
  EngineMode,
  EntityType,
  SourceBook,
} from '../types/compendium';
import {
  ATTR_LABELS,
  RACE_DICE_TEMPLATES,
  calculateSkillPct,
  getAttributeBonusText,
  getIqSkillBonus,
  parseAndRollDice,
  rollFullCharacter,
  type AttrKey,
  type RolledAttribute,
} from '../utils/palladiumRules';
import { EntityCodexView } from './EntityCodexView';
import { CitationBadge } from './CitationBadge';

export type RulesSubTab = 'codex' | 'roller' | 'skill-calc';

interface CoreRulesViewProps {
  edition: EditionFilter;
  mode: EngineMode;
  hideLeaks: boolean;
  sources: SourceBook[];
  selectedSlug: string | null;
  activeTab: RulesSubTab;
  prefilledSkill?: CompendiumEntity | null;
  onChangeTab: (tab: RulesSubTab) => void;
  onSelectSlug: (slug: string | null, opts?: { replace?: boolean; label?: string }) => void;
  onNavigateEntity: (type: EntityType, slug: string, label?: string) => void;
  onOpenPage: (masterRef: string | number) => void;
  onJumpToIssue: (issueCode: string) => void;
  onOpenNetworkFocus?: (focusSlug: string | null, label?: string) => void;
  onActiveLabelChange?: (label: string) => void;
}

function parseLeadingNumber(val: unknown, fallback: number): number {
  if (typeof val === 'number' && Number.isFinite(val)) return val;
  const m = String(val ?? '').match(/-?\d+/);
  return m ? Number(m[0]) : fallback;
}

export function CoreRulesView({
  edition,
  mode,
  hideLeaks,
  sources,
  selectedSlug,
  activeTab,
  prefilledSkill,
  onChangeTab,
  onSelectSlug,
  onNavigateEntity,
  onOpenPage,
  onJumpToIssue,
  onOpenNetworkFocus,
  onActiveLabelChange,
}: CoreRulesViewProps) {
  // Attribute Roller state
  const [raceId, setRaceId] = useState('human');
  const [allowExceptional, setAllowExceptional] = useState(true);
  const [rolled, setRolled] = useState<RolledAttribute[]>(() =>
    rollFullCharacter(RACE_DICE_TEMPLATES[0], true),
  );
  const [copiedRoll, setCopiedRoll] = useState(false);

  // Skill Calculator state
  const [skillsCatalog, setSkillsCatalog] = useState<CompendiumEntity[]>([]);
  const [selectedSkillSlug, setSelectedSkillSlug] = useState('');
  const [skillName, setSkillName] = useState('Prowl');
  const [basePct, setBasePct] = useState(25);
  const [perLevelPct, setPerLevelPct] = useState(5);
  const [charLevel, setCharLevel] = useState(1);
  const [occBonus, setOccBonus] = useState(10);
  const [iqScore, setIqScore] = useState(16);
  const [lastD100, setLastD100] = useState<number | null>(null);

  const selectedRace = RACE_DICE_TEMPLATES.find((r) => r.id === raceId) ?? RACE_DICE_TEMPLATES[0];

  useEffect(() => {
    const ctrl = new AbortController();
    fetchEntities(
      { type: 'skills', edition, mode, hideLeaks, limit: 200, offset: 0, sort: 'name' },
      ctrl.signal,
    )
      .then((res) => setSkillsCatalog(res.items))
      .catch(() => {
        // non-fatal: calculator still works with manual inputs
      });
    return () => ctrl.abort();
  }, [edition, mode, hideLeaks]);

  useEffect(() => {
    if (!prefilledSkill) return;
    setSelectedSkillSlug(prefilledSkill.slug);
    setSkillName(prefilledSkill.name);
    setBasePct(parseLeadingNumber(prefilledSkill.base_pct ?? prefilledSkill.base_percent, 30));
    setPerLevelPct(parseLeadingNumber(prefilledSkill.per_level_pct ?? prefilledSkill.per_level_percent, 5));
    setLastD100(null);
  }, [prefilledSkill]);

  const handleSelectRace = (nextId: string) => {
    setRaceId(nextId);
    const tpl = RACE_DICE_TEMPLATES.find((r) => r.id === nextId) ?? RACE_DICE_TEMPLATES[0];
    setRolled(rollFullCharacter(tpl, allowExceptional));
  };

  const handleRerollAll = () => {
    setRolled(rollFullCharacter(selectedRace, allowExceptional));
  };

  const handleRerollSingle = (key: AttrKey) => {
    const next = parseAndRollDice(selectedRace.dice[key], allowExceptional);
    setRolled((prev) =>
      prev.map((row) =>
        row.key === key
          ? { key, ...next, bonusText: getAttributeBonusText(key, next.total) }
          : row,
      ),
    );
  };

  const handleCopyRollerSummary = async () => {
    const lines = [
      `Palladium Fantasy Character Attributes (${selectedRace.name} · ${selectedRace.sourceRef})`,
      ...rolled.map(
        (r) =>
          `${ATTR_LABELS[r.key].short.padEnd(4)} ${String(r.total).padStart(2)} [${r.formula}: ${r.baseDice.join('+')}${
            r.flatBonus ? `+${r.flatBonus}` : ''
          }${r.exceptionalDice.length ? ` + exc(${r.exceptionalDice.join('+')})` : ''}] — ${r.bonusText}`,
      ),
    ];
    try {
      await navigator.clipboard.writeText(lines.join('\n'));
      setCopiedRoll(true);
      window.setTimeout(() => setCopiedRoll(false), 1600);
    } catch {
      // clipboard unavailable
    }
  };

  const iqBonus = getIqSkillBonus(iqScore);
  const calc = calculateSkillPct({
    basePct,
    perLevelPct,
    level: charLevel,
    occBonus,
    iqBonus,
    mode,
  });

  const applyCatalogSkill = (slug: string) => {
    setSelectedSkillSlug(slug);
    const found = skillsCatalog.find((s) => s.slug === slug);
    if (!found) return;
    setSkillName(found.name);
    setBasePct(parseLeadingNumber(found.base_pct ?? found.base_percent, 30));
    setPerLevelPct(parseLeadingNumber(found.per_level_pct ?? found.per_level_percent, 5));
    setLastD100(null);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
      <div
        style={{
          padding: '10px 20px 0',
          background: 'var(--bg-folio)',
          borderBottom: '1px solid var(--border-hairline)',
        }}
      >
        <div className="tab-bar" style={{ marginBottom: 0, borderBottom: 0 }} role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'codex'}
            className={`tab-btn${activeTab === 'codex' ? ' active' : ''}`}
            onClick={() => onChangeTab('codex')}
          >
            <BookMarked size={15} strokeWidth={1.75} />
            Core Rules &amp; Tables
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'roller'}
            className={`tab-btn${activeTab === 'roller' ? ' active' : ''}`}
            onClick={() => onChangeTab('roller')}
          >
            <Dices size={15} strokeWidth={1.75} />
            3D6 Attribute Roller
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'skill-calc'}
            className={`tab-btn${activeTab === 'skill-calc' ? ' active' : ''}`}
            onClick={() => onChangeTab('skill-calc')}
          >
            <Calculator size={15} strokeWidth={1.75} />
            Skill % Calculator
          </button>
        </div>
      </div>

      {activeTab === 'codex' && (
        <EntityCodexView
          entityType="rules"
          edition={edition}
          mode={mode}
          hideLeaks={hideLeaks}
          sources={sources}
          selectedSlug={selectedSlug}
          onSelectSlug={onSelectSlug}
          onNavigateEntity={onNavigateEntity}
          onOpenPage={onOpenPage}
          onJumpToIssue={onJumpToIssue}
          onOpenNetworkFocus={onOpenNetworkFocus}
          onActiveLabelChange={onActiveLabelChange}
        />
      )}

      {activeTab === 'roller' && (
        <div className="scroll-workspace">
          <div style={{ maxWidth: 920 }}>
            <div className="workspace-header">
              <div>
                <h1 className="page-title">Palladium 3D6 Attribute Roller</h1>
                <p className="page-subtitle">
                  Rolls all eight Palladium Fantasy attributes per <span className="mono">B01 M-0050</span>:
                  natural 16–18 on <span className="mono">3D6</span> adds <span className="mono">+1D6</span> (exploding
                  once on a 6), natural 12 on <span className="mono">2D6</span> adds <span className="mono">+1D6</span>{' '}
                  (non-exploding), and <span className="mono">4D6+</span> rolls never add bonus dice.
                </p>
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <CitationBadge masterId="M-0050" masterPage={50} bookCode="B01" onOpenPage={onOpenPage} />
                <CitationBadge masterId="M-0052" masterPage={52} bookCode="B01" onOpenPage={onOpenPage} />
                <button type="button" className="btn btn-primary" onClick={handleRerollAll}>
                  <Dices size={15} strokeWidth={1.75} />
                  Roll All 8 Attributes
                </button>
                <button type="button" className="btn" onClick={handleCopyRollerSummary}>
                  {copiedRoll ? <Check size={14} strokeWidth={1.75} /> : <Copy size={14} strokeWidth={1.75} />}
                  {copiedRoll ? 'Copied' : 'Copy Sheet'}
                </button>
              </div>
            </div>

            <div className="panel" style={{ marginBottom: 18 }}>
              <div className="panel-body" style={{ display: 'flex', flexWrap: 'wrap', gap: 14, alignItems: 'center' }}>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: 8, fontSize: '0.86rem', fontWeight: 600 }}>
                  <span>Race Template</span>
                  <select
                    className="select-field"
                    value={raceId}
                    onChange={(e) => handleSelectRace(e.target.value)}
                  >
                    {RACE_DICE_TEMPLATES.map((tpl) => (
                      <option key={tpl.id} value={tpl.id}>
                        {tpl.name} ({tpl.sourceRef})
                      </option>
                    ))}
                  </select>
                </label>

                <label style={{ display: 'inline-flex', alignItems: 'center', gap: 7, fontSize: '0.86rem', cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={allowExceptional}
                    onChange={(e) => {
                      const next = e.target.checked;
                      setAllowExceptional(next);
                      setRolled(rollFullCharacter(selectedRace, next));
                    }}
                  />
                  <span>Enable 2e Exceptional Dice (3D6: 16–18 +1D6, once on 6; 2D6: 12 +1D6; 4D6+: none)</span>
                </label>

                <button
                  type="button"
                  className="btn btn-sm"
                  style={{ marginLeft: 'auto' }}
                  onClick={() => {
                    const iqRow = rolled.find((r) => r.key === 'IQ');
                    if (iqRow) setIqScore(iqRow.total);
                    onChangeTab('skill-calc');
                  }}
                >
                  Send I.Q. ({rolled.find((r) => r.key === 'IQ')?.total ?? 10}) to Skill Calc
                </button>
              </div>
            </div>

            <div className="panel">
              <div style={{ overflowX: 'auto' }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Attribute</th>
                      <th>Dice</th>
                      <th>Roll Breakdown</th>
                      <th style={{ textAlign: 'right' }}>Total</th>
                      <th>Palladium 2e Bonus</th>
                      <th style={{ width: 92 }} />
                    </tr>
                  </thead>
                  <tbody>
                    {rolled.map((row) => (
                      <tr key={row.key} style={{ cursor: 'default' }}>
                        <td>
                          <strong>{ATTR_LABELS[row.key].short}</strong>{' '}
                          <span style={{ color: 'var(--ink-muted)', fontSize: '0.8rem' }}>
                            {ATTR_LABELS[row.key].full}
                          </span>
                        </td>
                        <td className="mono">{row.formula}</td>
                        <td className="mono" style={{ fontSize: '0.8rem', color: 'var(--ink-secondary)' }}>
                          [{row.baseDice.join(' + ')}]
                          {row.flatBonus > 0 ? ` + ${row.flatBonus}` : ''}
                          {row.exceptionalDice.length > 0 && (
                            <span style={{ color: 'var(--status-rectified)', fontWeight: 600 }}>
                              {' '}
                              + exc[{row.exceptionalDice.join(' + ')}]
                            </span>
                          )}
                        </td>
                        <td className="mono" style={{ textAlign: 'right', fontSize: '1.05rem', fontWeight: 700 }}>
                          {row.total}
                        </td>
                        <td>
                          <span className={row.total >= 16 ? 'badge verified' : undefined}>{row.bonusText}</span>
                        </td>
                        <td style={{ textAlign: 'right' }}>
                          <button
                            type="button"
                            className="btn btn-sm"
                            onClick={() => handleRerollSingle(row.key)}
                            aria-label={`Reroll ${ATTR_LABELS[row.key].short}`}
                          >
                            <RefreshCw size={12} strokeWidth={1.75} />
                            Roll
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      )}

      {activeTab === 'skill-calc' && (
        <div className="scroll-workspace">
          <div style={{ maxWidth: 880 }}>
            <div className="workspace-header">
              <div>
                <h1 className="page-title">Palladium Skill % Calculator</h1>
                <p className="page-subtitle">
                  Computes exact percentile progression (<span className="mono">Base + (+/Lvl × (Level − 1)) + O.C.C. + I.Q.</span>)
                  and compares uncapped RAW totals against the standard Palladium 2e 98% ceiling.
                </p>
              </div>
              <span className={`badge ${mode === 'rectified' ? 'rectified' : 'edition-2e'}`}>
                Active Engine: {mode === 'rectified' ? 'Rectified (98% Cap)' : 'RAW (Uncapped)'}
              </span>
            </div>

            <div className="dashboard-grid" style={{ gridTemplateColumns: 'minmax(0, 1.2fr) minmax(260px, 1fr)' }}>
              <section className="panel">
                <div className="panel-header">
                  <h2 className="panel-title">Skill Parameters</h2>
                </div>
                <div className="panel-body" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  {skillsCatalog.length > 0 && (
                    <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.84rem', fontWeight: 600 }}>
                      <span>Load Skill from Compendium ({skillsCatalog.length} available)</span>
                      <select
                        className="select-field"
                        value={selectedSkillSlug}
                        onChange={(e) => applyCatalogSkill(e.target.value)}
                      >
                        <option value="">Manual entry...</option>
                        {skillsCatalog.map((s) => (
                          <option key={s.slug} value={s.slug}>
                            {s.name} ({s.base_pct ?? '—'}% / +{s.per_level_pct ?? '—'}%)
                          </option>
                        ))}
                      </select>
                    </label>
                  )}

                  <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.84rem', fontWeight: 600 }}>
                    <span>Skill Name</span>
                    <input
                      type="text"
                      className="input-field"
                      value={skillName}
                      onChange={(e) => setSkillName(e.target.value)}
                    />
                  </label>

                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 10 }}>
                    <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.84rem', fontWeight: 600 }}>
                      <span>Base % (Level 1)</span>
                      <input
                        type="number"
                        className="input-field mono"
                        min={1}
                        max={98}
                        value={basePct}
                        onChange={(e) => setBasePct(Number(e.target.value) || 0)}
                      />
                    </label>
                    <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.84rem', fontWeight: 600 }}>
                      <span>Per-Level Gain (+%)</span>
                      <input
                        type="number"
                        className="input-field mono"
                        min={0}
                        max={20}
                        value={perLevelPct}
                        onChange={(e) => setPerLevelPct(Number(e.target.value) || 0)}
                      />
                    </label>
                    <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.84rem', fontWeight: 600 }}>
                      <span>Character Level (1–15)</span>
                      <input
                        type="number"
                        className="input-field mono"
                        min={1}
                        max={20}
                        value={charLevel}
                        onChange={(e) => setCharLevel(Math.max(1, Number(e.target.value) || 1))}
                      />
                    </label>
                    <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.84rem', fontWeight: 600 }}>
                      <span>O.C.C. / Misc Bonus (+%)</span>
                      <input
                        type="number"
                        className="input-field mono"
                        min={-30}
                        max={50}
                        value={occBonus}
                        onChange={(e) => setOccBonus(Number(e.target.value) || 0)}
                      />
                    </label>
                  </div>

                  <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.84rem', fontWeight: 600 }}>
                    <span>Character I.Q. Score (Bonus: +{iqBonus}%)</span>
                    <input
                      type="number"
                      className="input-field mono"
                      min={3}
                      max={35}
                      value={iqScore}
                      onChange={(e) => setIqScore(Number(e.target.value) || 10)}
                    />
                  </label>
                </div>
              </section>

              <section className="panel">
                <div className="panel-header">
                  <h2 className="panel-title">Computed Target %</h2>
                  <span className="badge mono">Lvl {charLevel}</span>
                </div>
                <div className="panel-body" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between' }}>
                    <span style={{ fontWeight: 600 }}>{skillName || 'Unnamed Skill'}</span>
                    <span
                      className="mono"
                      style={{ fontSize: '1.8rem', fontWeight: 700, color: 'var(--accent-prussian)' }}
                    >
                      {calc.effectiveTotal}%
                    </span>
                  </div>

                  <table className="data-table">
                    <tbody>
                      <tr style={{ cursor: 'default' }}>
                        <td>Base %</td>
                        <td className="mono" style={{ textAlign: 'right' }}>{basePct}%</td>
                      </tr>
                      <tr style={{ cursor: 'default' }}>
                        <td>Level Progression ({charLevel - 1} × +{perLevelPct}%)</td>
                        <td className="mono" style={{ textAlign: 'right' }}>+{calc.levelGain}%</td>
                      </tr>
                      <tr style={{ cursor: 'default' }}>
                        <td>O.C.C. / Misc Bonus</td>
                        <td className="mono" style={{ textAlign: 'right' }}>
                          {occBonus >= 0 ? `+${occBonus}%` : `${occBonus}%`}
                        </td>
                      </tr>
                      <tr style={{ cursor: 'default' }}>
                        <td>I.Q. {iqScore} One-Time Bonus</td>
                        <td className="mono" style={{ textAlign: 'right' }}>+{iqBonus}%</td>
                      </tr>
                      <tr style={{ cursor: 'default' }}>
                        <td><strong>RAW Sum / Rectified (98% Cap)</strong></td>
                        <td className="mono" style={{ textAlign: 'right', fontWeight: 700 }}>
                          {calc.rawTotal}% / {calc.rectifiedTotal}%
                        </td>
                      </tr>
                    </tbody>
                  </table>

                  {calc.wasCapped && (
                    <div className="callout rectified" style={{ marginBottom: 0 }}>
                      Raw total ({calc.rawTotal}%) exceeds the Palladium 2e 98% maximum skill cap (99–100 always fails).
                    </div>
                  )}

                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, paddingTop: 4 }}>
                    <button
                      type="button"
                      className="btn btn-primary"
                      onClick={() => setLastD100(Math.floor(Math.random() * 100) + 1)}
                    >
                      <Dices size={15} strokeWidth={1.75} />
                      Test 1D100 Roll
                    </button>
                    {lastD100 !== null && (
                      <span
                        className={`badge mono ${lastD100 <= calc.effectiveTotal && lastD100 < 99 ? 'verified' : 'quarantine'}`}
                        style={{ fontSize: '0.84rem', padding: '4px 9px' }}
                      >
                        Rolled {lastD100} —{' '}
                        {lastD100 <= calc.effectiveTotal && lastD100 < 99 ? 'SUCCESS' : 'FAIL'}
                      </span>
                    )}
                  </div>
                </div>
              </section>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
