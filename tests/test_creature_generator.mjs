import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

import {
  adjustCombatantPool,
  applyDamageToCombatant,
  detectCreatureAgeStages,
  formatEncounterMarkdown,
  formatSpecimensText,
  generateCombatReadyEncounter,
  generateRapidCreatureStats,
  parseCreatureAttacks,
  parseCreatureAttacksPerMelee,
  parseCreatureBonuses,
  parseCreatureFormula,
  rerollEncounterInitiative,
  rollCreatureAttackDamage,
} from '../web/src/utils/creatureGenerator.ts';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PROJECT_ROOT = path.resolve(__dirname, '..');
const CREATURES_JSON = path.join(PROJECT_ROOT, 'web', 'public', 'data', 'entities', 'creatures.json');

// Deterministic mid-die RNG (returns 0.5 -> rolls 4 on d6, 3 on d4, 11 on d20)
const fixedMidRng = () => 0.5;

test('parseCreatureFormula: supports standard dice, multipliers, prefix flat+dice, attributes, and per-level scaling', () => {
  // 3D6 -> [4,4,4] = 12
  const r1 = parseCreatureFormula('3D6', { rng: fixedMidRng });
  assert.equal(r1.rollable, true);
  assert.equal(r1.total, 12);

  // Prefix flat + dice (Demon style): 24+2D6 -> 24 + 8 = 32
  const r2 = parseCreatureFormula('24+2D6', { rng: fixedMidRng });
  assert.equal(r2.rollable, true);
  assert.equal(r2.total, 32);

  // Minimum clamp: 16+2D6 (20 minimum) with min rng (rolls 1,1 -> 18 -> clamped to 20)
  const rMin = parseCreatureFormula('16+2D6 (20 minimum)', { rng: () => 0.0 });
  assert.equal(rMin.total, 20);

  // Multiplier + flat: 3D4x100+40 -> [3,3,3]=9*100+40 = 940
  const r3 = parseCreatureFormula('3D4x100+40', { rng: fixedMidRng });
  assert.equal(r3.total, 940);

  // Attribute + per-level: "P.E. attribute number plus 1D6 per level of experience." at Lvl 4, PE=18 -> 18 + 4*4 = 34
  const r4 = parseCreatureFormula('P.E. attribute number plus 1D6 per level of experience.', {
    attrs: { PE: 18 },
    level: 4,
    rng: fixedMidRng,
  });
  assert.equal(r4.rollable, true);
  assert.equal(r4.total, 34);

  // Attribute + flat + per-level (Grimbor): "P.E. +20 in addition to 2D6 per level of experience." at Lvl 2, PE=20 -> 20 + 20 + 16 = 56
  const r5 = parseCreatureFormula('P.E. +20 in addition to 2D6 per level of experience.', {
    attrs: { PE: 20 },
    level: 2,
    rng: fixedMidRng,
  });
  assert.equal(r5.total, 56);

  // Attribute multiplier: "M.E.x5" with ME=14 -> 70
  const r6 = parseCreatureFormula('M.E.x5', { attrs: { ME: 14 }, rng: fixedMidRng });
  assert.equal(r6.total, 70);

  // Non-rollable values NEVER fabricate numbers
  for (const blank of [null, '', 'Not applicable.', 'None; needs armor.', 'Varies']) {
    const rNull = parseCreatureFormula(blank, { rng: fixedMidRng });
    assert.equal(rNull.rollable, false, `Expected non-rollable for ${blank}`);
    assert.equal(rNull.total, null);
  }
});

test('parseCreatureFormula: selects Adult vs Hatchling stage cleanly for Dragons', () => {
  const dragonHp = 'Adult: 3D4x100+40 plus P.E. number; Hatchling: 4D6x10';
  const adult = parseCreatureFormula(dragonHp, { stage: 'adult', attrs: { PE: 22 }, rng: fixedMidRng });
  const hatch = parseCreatureFormula(dragonHp, { stage: 'hatchling', attrs: { PE: 22 }, rng: fixedMidRng });
  assert.equal(adult.total, 962); // 9*100 + 40 + 22
  assert.equal(hatch.total, 160); // 16*10
});

test('parseCreatureBonuses & parseCreatureAttacksPerMelee & parseCreatureAttacks parse real Palladium phrasing', () => {
  const b = parseCreatureBonuses(
    '+3 on initiative, +4 to strike, parry, dodge, +6 to damage, +3 to roll with impact, +2 to pull punch, +5 to save vs magic, +4 to save vs poison and disease, +7 to save vs horror factor',
  );
  assert.equal(b.initiative, 3);
  assert.equal(b.strike, 4);
  assert.equal(b.parry, 4);
  assert.equal(b.dodge, 4);
  assert.equal(b.damage, 6);
  assert.equal(b.rollWithImpact, 3);
  assert.equal(b.pullPunch, 2);
  assert.equal(b.saveMagic, 5);
  assert.equal(b.savePoison, 4);
  assert.equal(b.saveHorrorFactor, 7);

  assert.equal(parseCreatureAttacksPerMelee('Four hand to hand attacks per melee round.').count, 4);
  assert.equal(parseCreatureAttacksPerMelee('Nine (9) attacks per melee!').count, 9);
  assert.equal(parseCreatureAttacksPerMelee('2; claws do 1D4').count, 2);

  const attacks = parseCreatureAttacks('Bite inflicts 2D4 points of damage, punch 2D6 +P.S. damage bonus.');
  assert.equal(attacks.length, 2);
  assert.equal(attacks[0].formula, '2D4');
  assert.equal(attacks[1].formula, '2D6');
  const dmgRoll = rollCreatureAttackDamage(attacks[1], 8, fixedMidRng);
  assert.equal(dmgRoll.total, 16); // [4,4] + 8
});

test('applyDamageToCombatant enforces Palladium 2e Natural A.R. bands and S.D.C.->H.P. overflow', () => {
  const mockCreature = {
    slug: 'test-drake',
    name: 'Test Drake',
    creature_type: 'dragon',
    alignment: 'Anarchist',
    attributes_json: JSON.stringify({ IQ: '3D6', ME: '3D6', MA: '3D6', PS: '20', PP: '18', PE: '18', PB: '2D6', Spd: '20' }),
    hit_points: '40',
    sdc: '25',
    natural_ar: '12',
    ppe: '60',
    isp: null,
    horror_factor: '14',
    attacks_per_melee: 'Four',
    damage_summary: 'Claw does 2D6, Bite does 3D6.',
    bonuses_summary: '+2 on initiative, +2 to strike, parry, dodge, +3 to save vs magic.',
  };

  const enc = generateCombatReadyEncounter(mockCreature, { count: 2, level: 1, rng: fixedMidRng });
  assert.equal(enc.combatants.length, 2);
  const c0 = enc.combatants[0];
  // P.P. 18 -> +2 combat bonus; +2 printed -> +4 strike/parry/dodge
  assert.equal(c0.combatTotals.strike, 4);
  assert.equal(c0.combatTotals.parry, 4);
  assert.equal(c0.combatTotals.dodge, 4);
  // P.S. 20 -> +5 H2H dmg bonus
  assert.equal(c0.combatTotals.damageBonus, 5);
  // P.E. 18 -> +2 vs magic/poison; +3 printed -> +5 magic
  assert.equal(c0.saves.magic, 5);
  assert.equal(c0.naturalAr, 12);

  // Attack roll 3 -> automatic miss (1-4)
  const miss = applyDamageToCombatant(c0, 15, 3);
  assert.equal(miss.penetrated, false);
  assert.equal(miss.combatant.pools.sdcCurrent, 25);

  // Attack roll 10 (<= Natural A.R. 12) -> deflected
  const bounce = applyDamageToCombatant(c0, 15, 10);
  assert.equal(bounce.penetrated, false);
  assert.equal(bounce.combatant.pools.sdcCurrent, 25);

  // Attack roll 15 (> Natural A.R. 12) for 35 dmg -> wipes 25 S.D.C. + 10 H.P.
  const hit = applyDamageToCombatant(c0, 35, 15);
  assert.equal(hit.penetrated, true);
  assert.equal(hit.sdcTaken, 25);
  assert.equal(hit.hpTaken, 10);
  assert.equal(hit.combatant.pools.sdcCurrent, 0);
  assert.equal(hit.combatant.pools.hpCurrent, 30);
  assert.equal(hit.combatant.status, 'Bloodied');

  // Direct lethal damage -> Dead
  const kill = applyDamageToCombatant(hit.combatant, 50);
  assert.equal(kill.combatant.pools.hpCurrent, 0);
  assert.equal(kill.combatant.status, 'Dead');

  // Pool adjustment clamps safely within [0, max]
  const spent = adjustCombatantPool(c0, 'ppe', -25);
  assert.equal(spent.pools.ppeCurrent, 35);
  const capped = adjustCombatantPool(spent, 'ppe', 999);
  assert.equal(capped.pools.ppeCurrent, 60);

  // Re-roll initiative advances round and resets attacksRemaining
  const nextRound = rerollEncounterInitiative(enc, fixedMidRng);
  assert.equal(nextRound.round, 2);
  assert.equal(nextRound.combatants[0].attacksRemaining, 4);

  // Export formatters produce non-empty clean sheets
  assert.match(formatSpecimensText([c0.specimen]), /Test Drake #1/);
  assert.match(formatEncounterMarkdown(enc), /## Encounter: Test Drake/);
});

test('all live bestiary creatures generate cleanly without exceptions or NaN values', () => {
  const creatures = JSON.parse(fs.readFileSync(CREATURES_JSON, 'utf8'));
  assert.ok(creatures.length >= 390, `Expected >= 390 creatures, got ${creatures.length}`);

  let rollableHpCount = 0;
  let dragonStageCount = 0;
  for (const creature of creatures) {
    const stages = detectCreatureAgeStages(creature);
    if (stages.length > 1) dragonStageCount += 1;

    const spec = generateRapidCreatureStats(creature, { level: 3, stage: stages[0], rng: fixedMidRng });
    assert.ok(spec.label.includes(creature.name));
    if (spec.hitPoints.rollable) {
      rollableHpCount += 1;
      assert.ok(Number.isFinite(spec.hitPoints.total), `NaN HP on ${creature.slug}`);
    }
    if (spec.sdc.rollable) assert.ok(Number.isFinite(spec.sdc.total), `NaN SDC on ${creature.slug}`);
    if (spec.ppe.rollable) assert.ok(Number.isFinite(spec.ppe.total), `NaN PPE on ${creature.slug}`);
    if (spec.isp.rollable) assert.ok(Number.isFinite(spec.isp.total), `NaN ISP on ${creature.slug}`);

    const enc = generateCombatReadyEncounter(creature, { count: 2, level: 2, stage: stages[0], rng: fixedMidRng });
    assert.equal(enc.combatants.length, 2);
    assert.ok(Number.isFinite(enc.combatants[0].initiativeTotal), `NaN init on ${creature.slug}`);
  }
  assert.ok(rollableHpCount >= 320, `Expected >= 320 rollable HP creatures, got ${rollableHpCount}`);
  assert.ok(dragonStageCount >= 5, `Expected >= 5 multi-stage dragons, got ${dragonStageCount}`);
});
