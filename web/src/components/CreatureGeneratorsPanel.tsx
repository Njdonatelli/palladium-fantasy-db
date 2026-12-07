import { useEffect, useMemo, useState } from 'react';
import {
  Check,
  Copy,
  Dices,
  Heart,
  RotateCcw,
  Shield,
  Sparkles,
  Swords,
} from 'lucide-react';
import type { CompendiumEntity } from '../types/compendium';
import {
  adjustCombatantPool,
  applyDamageToCombatant,
  detectCreatureAgeStages,
  formatEncounterMarkdown,
  formatSpecimensText,
  generateCombatReadyEncounter,
  generateRapidCreatureStats,
  rerollEncounterInitiative,
  rollCreatureAttackDamage,
  type CombatEncounterState,
  type CombatReadyCreature,
  type CreatureAgeStage,
  type GeneratedCreatureSpecimen,
} from '../utils/creatureGenerator';

interface CreatureGeneratorsPanelProps {
  creature: CompendiumEntity;
}

type GeneratorTab = 'rapid' | 'combat';

function fmtMod(n: number): string {
  return n >= 0 ? `+${n}` : `${n}`;
}

export function CreatureGeneratorsPanel({ creature }: CreatureGeneratorsPanelProps) {
  const ageStages = useMemo(() => detectCreatureAgeStages(creature), [creature]);
  const [activeTab, setActiveTab] = useState<GeneratorTab>('rapid');
  const [level, setLevel] = useState<number>(1);
  const [stage, setStage] = useState<CreatureAgeStage>(ageStages[0]);
  const [rapidCount, setRapidCount] = useState<number>(1);
  const [combatCount, setCombatCount] = useState<number>(2);
  const [allowExceptional, setAllowExceptional] = useState<boolean>(false);

  const [specimens, setSpecimens] = useState<GeneratedCreatureSpecimen[]>([]);
  const [encounter, setEncounter] = useState<CombatEncounterState | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [dmgInputs, setDmgInputs] = useState<Record<string, { roll: string; dmg: string }>>({});

  // Reset and roll a fresh 1-specimen preview whenever the user selects a new creature
  useEffect(() => {
    const initialStage = detectCreatureAgeStages(creature)[0];
    setStage(initialStage);
    setLevel(1);
    setSpecimens([
      generateRapidCreatureStats(creature, {
        index: 1,
        level: 1,
        stage: initialStage,
        allowExceptional: false,
      }),
    ]);
    setEncounter(
      generateCombatReadyEncounter(creature, {
        count: 2,
        level: 1,
        stage: initialStage,
        allowExceptional: false,
      }),
    );
    setDmgInputs({});
    setCopiedKey(null);
  }, [creature]);

  const handleRollRapid = (nextCount = rapidCount, nextLevel = level, nextStage = stage, nextExc = allowExceptional) => {
    const rolled: GeneratedCreatureSpecimen[] = [];
    for (let i = 1; i <= nextCount; i += 1) {
      rolled.push(
        generateRapidCreatureStats(creature, {
          index: i,
          level: nextLevel,
          stage: nextStage,
          allowExceptional: nextExc,
        }),
      );
    }
    setSpecimens(rolled);
  };

  const handleSpawnEncounter = (nextCount = combatCount, nextLevel = level, nextStage = stage, nextExc = allowExceptional) => {
    setEncounter(
      generateCombatReadyEncounter(creature, {
        count: nextCount,
        level: nextLevel,
        stage: nextStage,
        allowExceptional: nextExc,
      }),
    );
    setDmgInputs({});
  };

  const handleCopyText = (key: string, text: string) => {
    if (typeof navigator !== 'undefined' && navigator.clipboard) {
      navigator.clipboard.writeText(text).catch(() => {});
    }
    setCopiedKey(key);
    window.setTimeout(() => {
      setCopiedKey((prev) => (prev === key ? null : prev));
    }, 1800);
  };

  const updateCombatant = (id: string, updater: (c: CombatReadyCreature) => CombatReadyCreature) => {
    setEncounter((prev) =>
      prev
        ? {
            ...prev,
            combatants: prev.combatants.map((c) => (c.id === id ? updater(c) : c)),
          }
        : prev,
    );
  };

  const handleApplyIncomingAttack = (c: CombatReadyCreature) => {
    const entry = dmgInputs[c.id] ?? { roll: '', dmg: '' };
    const dmg = Number(entry.dmg);
    if (!Number.isFinite(dmg) || dmg <= 0) return;
    const rollVal = entry.roll.trim() === '' ? null : Number(entry.roll);
    updateCombatant(c.id, (cur) => applyDamageToCombatant(cur, dmg, Number.isFinite(rollVal) ? rollVal : null).combatant);
    setDmgInputs((prev) => ({ ...prev, [c.id]: { roll: '', dmg: '' } }));
  };

  return (
    <section id="folio-generators" className="creature-gen-panel" aria-label="Creature generators">
      <div className="creature-gen-header">
        <div className="creature-gen-tabs" role="tablist" aria-label="Creature generator modes">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'rapid'}
            className={`creature-gen-tab${activeTab === 'rapid' ? ' active' : ''}`}
            onClick={() => setActiveTab('rapid')}
          >
            <Dices size={14} strokeWidth={1.8} />
            Rapid Stat Generator
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'combat'}
            className={`creature-gen-tab${activeTab === 'combat' ? ' active' : ''}`}
            onClick={() => setActiveTab('combat')}
          >
            <Swords size={14} strokeWidth={1.8} />
            Combat-Ready Encounter
          </button>
        </div>

        <span className="creature-gen-sub">
          Zero-hallucination · rolls exact printed formulas
        </span>
      </div>

      <div className="creature-gen-controls">
        <label className="creature-gen-field">
          <span>Level</span>
          <select
            className="select-field"
            value={level}
            onChange={(e) => {
              const lv = Number(e.target.value);
              setLevel(lv);
              if (activeTab === 'rapid') handleRollRapid(rapidCount, lv, stage, allowExceptional);
              else handleSpawnEncounter(combatCount, lv, stage, allowExceptional);
            }}
          >
            {Array.from({ length: 15 }, (_, i) => i + 1).map((lv) => (
              <option key={lv} value={lv}>
                Lvl {lv}
              </option>
            ))}
          </select>
        </label>

        {ageStages.length > 1 && (
          <label className="creature-gen-field">
            <span>Stage</span>
            <select
              className="select-field"
              value={stage}
              onChange={(e) => {
                const st = e.target.value as CreatureAgeStage;
                setStage(st);
                if (activeTab === 'rapid') handleRollRapid(rapidCount, level, st, allowExceptional);
                else handleSpawnEncounter(combatCount, level, st, allowExceptional);
              }}
            >
              <option value="adult">Adult</option>
              <option value="hatchling">Hatchling</option>
            </select>
          </label>
        )}

        {activeTab === 'rapid' ? (
          <label className="creature-gen-field">
            <span>Specimens</span>
            <select
              className="select-field"
              value={rapidCount}
              onChange={(e) => {
                const n = Number(e.target.value);
                setRapidCount(n);
                handleRollRapid(n, level, stage, allowExceptional);
              }}
            >
              <option value={1}>1 Specimen</option>
              <option value={3}>3 Specimens</option>
              <option value={5}>5 Specimens</option>
            </select>
          </label>
        ) : (
          <label className="creature-gen-field">
            <span>Combatants</span>
            <select
              className="select-field"
              value={combatCount}
              onChange={(e) => {
                const n = Number(e.target.value);
                setCombatCount(n);
                handleSpawnEncounter(n, level, stage, allowExceptional);
              }}
            >
              {[1, 2, 3, 4, 5, 6].map((n) => (
                <option key={n} value={n}>
                  {n} {n === 1 ? 'Combatant' : 'Combatants'}
                </option>
              ))}
            </select>
          </label>
        )}

        <label className="creature-gen-check" title="Palladium 2e rule (B01 M-0050): 3D6 natural 16-18 or 2D6 natural 12 adds +1D6">
          <input
            type="checkbox"
            checked={allowExceptional}
            onChange={(e) => {
              const next = e.target.checked;
              setAllowExceptional(next);
              if (activeTab === 'rapid') handleRollRapid(rapidCount, level, stage, next);
              else handleSpawnEncounter(combatCount, level, stage, next);
            }}
          />
          <span>2e Exceptional Dice</span>
        </label>

        <div className="creature-gen-actions">
          {activeTab === 'rapid' ? (
            <>
              <button
                type="button"
                className="btn btn-sm btn-primary"
                onClick={() => handleRollRapid()}
              >
                <Dices size={14} strokeWidth={1.8} />
                Roll {rapidCount > 1 ? `${rapidCount} Specimens` : 'Stats'}
              </button>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => handleCopyText('rapid', formatSpecimensText(specimens))}
              >
                {copiedKey === 'rapid' ? <Check size={14} /> : <Copy size={14} />}
                {copiedKey === 'rapid' ? 'Copied' : 'Copy Block'}
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                className="btn btn-sm btn-primary"
                onClick={() => handleSpawnEncounter()}
              >
                <Swords size={14} strokeWidth={1.8} />
                Roll Encounter
              </button>
              {encounter && (
                <>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => setEncounter((prev) => (prev ? rerollEncounterInitiative(prev) : prev))}
                    title="Advance to next melee round, re-roll 1D20 + Initiative, and reset Attacks/Melee"
                  >
                    <RotateCcw size={13} strokeWidth={1.8} />
                    Next Round (R{encounter.round + 1})
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => handleCopyText('combat', formatEncounterMarkdown(encounter))}
                  >
                    {copiedKey === 'combat' ? <Check size={14} /> : <Copy size={14} />}
                    {copiedKey === 'combat' ? 'Copied' : 'Copy Sheet'}
                  </button>
                </>
              )}
            </>
          )}
        </div>
      </div>

      {activeTab === 'rapid' ? (
        <div className="creature-gen-cards">
          {specimens.map((s) => (
            <div key={`${s.slug}-${s.index}`} className="creature-gen-card">
              <div className="creature-gen-card-head">
                <strong>{s.label}</strong>
                <span className="badge mono">Lvl {s.level}</span>
                {s.derivedBonuses.psSupernatural && (
                  <span className="badge">Supernatural P.S.</span>
                )}
              </div>

              <div className="creature-pool-grid">
                <div className="creature-pool-cell" title={s.hitPoints.breakdown}>
                  <span className="creature-pool-label">Hit Points</span>
                  <strong className="mono">{s.hitPoints.total ?? '—'}</strong>
                  <span className="creature-pool-formula">{s.hitPoints.breakdown}</span>
                </div>
                <div className="creature-pool-cell" title={s.sdc.breakdown}>
                  <span className="creature-pool-label">S.D.C.</span>
                  <strong className="mono">{s.sdc.total ?? '—'}</strong>
                  <span className="creature-pool-formula">{s.sdc.breakdown}</span>
                </div>
                <div className="creature-pool-cell" title={s.naturalAr.breakdown}>
                  <span className="creature-pool-label">Natural A.R.</span>
                  <strong className="mono">{s.naturalAr.total ?? 'None'}</strong>
                  <span className="creature-pool-formula">{s.naturalAr.breakdown}</span>
                </div>
                <div className="creature-pool-cell" title={s.ppe.breakdown}>
                  <span className="creature-pool-label">P.P.E.</span>
                  <strong className="mono">{s.ppe.total ?? '—'}</strong>
                  <span className="creature-pool-formula">{s.ppe.breakdown}</span>
                </div>
                {s.isp.raw && (
                  <div className="creature-pool-cell" title={s.isp.breakdown}>
                    <span className="creature-pool-label">I.S.P.</span>
                    <strong className="mono">{s.isp.total ?? '—'}</strong>
                    <span className="creature-pool-formula">{s.isp.breakdown}</span>
                  </div>
                )}
                <div className="creature-pool-cell" title={s.horrorFactor.breakdown}>
                  <span className="creature-pool-label">Horror Factor</span>
                  <strong className="mono">{s.horrorFactor.total ?? '—'}</strong>
                  <span className="creature-pool-formula">{s.horrorFactor.breakdown}</span>
                </div>
                <div className="creature-pool-cell">
                  <span className="creature-pool-label">Attacks / Melee</span>
                  <strong className="mono">{s.attacksPerMelee.count ?? '—'}</strong>
                  <span className="creature-pool-formula">
                    {s.attacksPerMelee.raw ?? 'Not specified'}
                  </span>
                </div>
              </div>

              {s.attributes.length > 0 ? (
                <div className="creature-attr-grid">
                  {s.attributes.map((a) => (
                    <div key={a.key} className="creature-attr-cell" title={`${a.formula} → ${a.breakdown}`}>
                      <div className="creature-attr-top">
                        <span className="creature-attr-key">{a.label}</span>
                        <strong className="mono creature-attr-val">{a.total ?? a.formula}</strong>
                      </div>
                      <div className="creature-attr-formula mono">{a.formula}</div>
                      <div className="creature-attr-bonus">{a.bonusText}</div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="creature-gen-note">
                  Individual 8-attribute dice are not printed in this creature&apos;s source entry; combat pools above are rolled directly from printed formulas.
                </div>
              )}
            </div>
          ))}
        </div>
      ) : encounter ? (
        <div className="creature-gen-cards">
          <div className="creature-round-bar">
            <span>
              <strong>Round {encounter.round}</strong> · Initiative Order ({encounter.combatants.length}{' '}
              {encounter.combatants.length === 1 ? 'combatant' : 'combatants'}, Lvl {encounter.level})
            </span>
            <span className="mono" style={{ fontSize: '0.75rem', color: 'var(--ink-muted)' }}>
              A.R. Rule: 1–4 miss · 5–A.R. deflected · &gt;A.R. S.D.C.→H.P.
            </span>
          </div>

          {encounter.combatants.map((c) => {
            const inputState = dmgInputs[c.id] ?? { roll: '', dmg: '' };
            const hpPct =
              c.pools.hpMax && c.pools.hpCurrent !== null
                ? Math.max(0, Math.min(100, Math.round((c.pools.hpCurrent / c.pools.hpMax) * 100)))
                : null;
            const sdcPct =
              c.pools.sdcMax && c.pools.sdcCurrent !== null
                ? Math.max(0, Math.min(100, Math.round((c.pools.sdcCurrent / c.pools.sdcMax) * 100)))
                : null;

            return (
              <div
                key={c.id}
                className={`creature-combat-card status-${c.status.toLowerCase()}`}
              >
                <div className="creature-combat-head">
                  <div className="creature-combat-title">
                    <span className="combat-init-badge mono" title={`1D20 (${c.initiativeDie}) ${fmtMod(c.initiativeBonus)}`}>
                      Init {c.initiativeTotal}
                    </span>
                    <strong>{c.label}</strong>
                    <span className={`combat-status-pill status-${c.status.toLowerCase()}`}>
                      {c.status}
                    </span>
                  </div>

                  <div className="creature-combat-quick">
                    <span className="badge mono">
                      <Shield size={11} /> A.R. {c.naturalAr ?? 'None'}
                    </span>
                    {c.horrorFactor !== null && (
                      <span className="badge mono">H.F. {c.horrorFactor}</span>
                    )}
                    {c.attacksPerMelee !== null && (
                      <button
                        type="button"
                        className="btn btn-sm mono"
                        title="Click to spend 1 attack this melee round"
                        onClick={() =>
                          updateCombatant(c.id, (cur) => ({
                            ...cur,
                            attacksRemaining:
                              cur.attacksRemaining !== null && cur.attacksRemaining > 0
                                ? cur.attacksRemaining - 1
                                : cur.attacksPerMelee,
                          }))
                        }
                      >
                        Atk {c.attacksRemaining ?? 0}/{c.attacksPerMelee}
                      </button>
                    )}
                  </div>
                </div>

                <div className="combat-mod-strip">
                  <span><strong>Strike</strong> <code className="mono">{fmtMod(c.combatTotals.strike)}</code></span>
                  <span><strong>Parry</strong> <code className="mono">{fmtMod(c.combatTotals.parry)}</code></span>
                  <span><strong>Dodge</strong> <code className="mono">{fmtMod(c.combatTotals.dodge)}</code></span>
                  <span><strong>Dmg</strong> <code className="mono">{fmtMod(c.combatTotals.damageBonus)}</code></span>
                  <span><strong>Roll</strong> <code className="mono">{fmtMod(c.combatTotals.rollWithImpact)}</code></span>
                  <span><strong>Saves:</strong> Magic <code className="mono">{fmtMod(c.saves.magic)}</code> · Poison <code className="mono">{fmtMod(c.saves.poison)}</code> · Psi <code className="mono">{fmtMod(c.saves.psionics)}</code> · H.F. <code className="mono">{fmtMod(c.saves.horrorFactor)}</code></span>
                </div>

                <div className="combat-trackers">
                  {c.pools.hpMax !== null && (
                    <div className="combat-tracker-row">
                      <div className="combat-tracker-label">
                        <Heart size={12} /> H.P.{' '}
                        <strong className="mono">{c.pools.hpCurrent}/{c.pools.hpMax}</strong>
                      </div>
                      <div className="combat-bar">
                        <div className="combat-bar-fill hp" style={{ width: `${hpPct ?? 0}%` }} />
                      </div>
                      <div className="combat-tracker-btns">
                        {[-10, -5, -1, 5].map((d) => (
                          <button
                            key={d}
                            type="button"
                            className="combat-mini-btn mono"
                            onClick={() => updateCombatant(c.id, (cur) => adjustCombatantPool(cur, 'hp', d))}
                          >
                            {d > 0 ? `+${d}` : d}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {c.pools.sdcMax !== null && (
                    <div className="combat-tracker-row">
                      <div className="combat-tracker-label">
                        <Shield size={12} /> S.D.C.{' '}
                        <strong className="mono">{c.pools.sdcCurrent}/{c.pools.sdcMax}</strong>
                      </div>
                      <div className="combat-bar">
                        <div className="combat-bar-fill sdc" style={{ width: `${sdcPct ?? 0}%` }} />
                      </div>
                      <div className="combat-tracker-btns">
                        {[-10, -5, -1, 5].map((d) => (
                          <button
                            key={d}
                            type="button"
                            className="combat-mini-btn mono"
                            onClick={() => updateCombatant(c.id, (cur) => adjustCombatantPool(cur, 'sdc', d))}
                          >
                            {d > 0 ? `+${d}` : d}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {c.pools.ppeMax !== null && (
                    <div className="combat-tracker-row">
                      <div className="combat-tracker-label">
                        <Sparkles size={12} /> P.P.E.{' '}
                        <strong className="mono">{c.pools.ppeCurrent}/{c.pools.ppeMax}</strong>
                      </div>
                      <div className="combat-tracker-btns">
                        {[-10, -5, -1, 5].map((d) => (
                          <button
                            key={d}
                            type="button"
                            className="combat-mini-btn mono"
                            onClick={() => updateCombatant(c.id, (cur) => adjustCombatantPool(cur, 'ppe', d))}
                          >
                            {d > 0 ? `+${d}` : d}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {c.pools.ispMax !== null && (
                    <div className="combat-tracker-row">
                      <div className="combat-tracker-label">
                        <Sparkles size={12} /> I.S.P.{' '}
                        <strong className="mono">{c.pools.ispCurrent}/{c.pools.ispMax}</strong>
                      </div>
                      <div className="combat-tracker-btns">
                        {[-10, -5, -1, 5].map((d) => (
                          <button
                            key={d}
                            type="button"
                            className="combat-mini-btn mono"
                            onClick={() => updateCombatant(c.id, (cur) => adjustCombatantPool(cur, 'isp', d))}
                          >
                            {d > 0 ? `+${d}` : d}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>

                <div className="combat-action-row">
                  <div className="combat-ar-form">
                    <input
                      type="number"
                      min={1}
                      max={40}
                      placeholder="Atk roll"
                      aria-label={`Attack roll against ${c.label}`}
                      className="input-field combat-mini-input"
                      value={inputState.roll}
                      onChange={(e) =>
                        setDmgInputs((prev) => ({
                          ...prev,
                          [c.id]: { ...inputState, roll: e.target.value },
                        }))
                      }
                    />
                    <input
                      type="number"
                      min={1}
                      placeholder="Damage"
                      aria-label={`Damage amount against ${c.label}`}
                      className="input-field combat-mini-input"
                      value={inputState.dmg}
                      onChange={(e) =>
                        setDmgInputs((prev) => ({
                          ...prev,
                          [c.id]: { ...inputState, dmg: e.target.value },
                        }))
                      }
                    />
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => handleApplyIncomingAttack(c)}
                    >
                      Apply Hit
                    </button>
                  </div>

                  {c.specimen.attacks.length > 0 && (
                    <div className="combat-attack-btns">
                      {c.specimen.attacks.map((atk) => (
                        <button
                          key={atk.id}
                          type="button"
                          className="combat-attack-chip"
                          onClick={() => {
                            const res = rollCreatureAttackDamage(atk, c.combatTotals.damageBonus);
                            updateCombatant(c.id, (cur) => ({
                              ...cur,
                              attacksRemaining:
                                cur.attacksRemaining !== null && cur.attacksRemaining > 0
                                  ? cur.attacksRemaining - 1
                                  : cur.attacksRemaining,
                              lastActionNote: res.breakdown,
                            }));
                          }}
                        >
                          <Dices size={11} />
                          {atk.label} ({atk.formula}
                          {atk.addsPsBonus && c.combatTotals.damageBonus > 0
                            ? fmtMod(c.combatTotals.damageBonus)
                            : ''}
                          )
                        </button>
                      ))}
                    </div>
                  )}
                </div>

                {c.lastActionNote && (
                  <div className="combat-last-note mono">{c.lastActionNote}</div>
                )}
              </div>
            );
          })}
        </div>
      ) : null}
    </section>
  );
}
