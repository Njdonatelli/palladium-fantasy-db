import test from 'node:test';
import assert from 'node:assert/strict';
import { reflowArchivalText } from '../web/src/utils/textReflow.ts';

test('unwraps PDF column breaks and rejoins hyphenated words in spell entries', () => {
  const raw =
    'Blinding Flash\n' +
    'Range: 10 feet (3 m) radius; up to 60 feet (18.3 m) away.\n' +
    'Duration: Instant\n' +
    'Saving Throw: Standard\n' +
    'P.P.E.: One\n' +
    'This invocation creates a sudden burst of intense, white light, tempo-\n' +
    'rarily blinding everyone in its ten foot (3 m) radius. Victims are blinded\n' +
    'for 1D4 melee rounds, with a penalty of -5 to strike, and -10 to parry\n' +
    'and dodge.';

  const out = reflowArchivalText(raw);
  assert.equal(
    out,
    'Blinding Flash\n' +
      'Range: 10 feet (3 m) radius; up to 60 feet (18.3 m) away.\n' +
      'Duration: Instant\n' +
      'Saving Throw: Standard\n' +
      'P.P.E.: One\n' +
      'This invocation creates a sudden burst of intense, white light, temporarily blinding everyone in its ten foot (3 m) radius. Victims are blinded for 1D4 melee rounds, with a penalty of -5 to strike, and -10 to parry and dodge.',
  );
});

test('removes soft hyphens and spurious mid-sentence blank lines', () => {
  const raw =
    'the attacker must roll 14 or higher to penetrate the armor and inflict \n' +
    "damage directly to his foe's body (deduct damage first from the physi\u00ad\n" +
    'cal S.D.C. of the body,\n\n' +
    'and when that is reduced to zero, deduct damage \n' +
    'from S.D.C. and hit points).';

  const out = reflowArchivalText(raw);
  assert.equal(
    out,
    "the attacker must roll 14 or higher to penetrate the armor and inflict damage directly to his foe's body (deduct damage first from the physical S.D.C. of the body, and when that is reduced to zero, deduct damage from S.D.C. and hit points).",
  );
});

test('preserves genuine compound hyphens across line wraps', () => {
  const raw = 'A half-\nelf warrior excels at hand-\nto-hand combat.';
  assert.equal(reflowArchivalText(raw), 'A half-elf warrior excels at hand-to-hand combat.');
});

test('collapses unnecessary blank lines after headings while preserving long narrative paragraph breaks', () => {
  const raw =
    'Monsters\n\n' +
    'Acid Lizard\n\n' +
    'Acid lizards appear to be small, harmless looking green lizards with black and red patches of color behind their head. They are not aggressive and usually try to run away from predators or humanoid captors.\n\n' +
    'However, acid lizards will fiercely defend their nests and attack when they feel cornered or threatened by intruders.';

  const out = reflowArchivalText(raw);
  assert.equal(
    out,
    'Monsters\n' +
      'Acid Lizard\n' +
      'Acid lizards appear to be small, harmless looking green lizards with black and red patches of color behind their head. They are not aggressive and usually try to run away from predators or humanoid captors.\n\n' +
      'However, acid lizards will fiercely defend their nests and attack when they feel cornered or threatened by intruders.',
  );
});

test('preserves pipe-separated tables and short vertical spell lists', () => {
  const table =
    'TYPE | 2-HANDED | DAMAGE | COST\n' +
    'Axe, battle | no | 3D6 | 40 gp\n' +
    'Short Sword | no | 2D4 | 40 gp';
  assert.equal(reflowArchivalText(table), table);

  const spellList = 'Agony\nBefuddle\nCalling\nCompulsion\nDetect Poison';
  assert.equal(reflowArchivalText(spellList), spellList);
});

test('unwraps consecutive single-newline prose sentences in rules body_text', () => {
  const raw =
    'Normal characters, with a P.S. of 3 to 16, can carry 10 times their\n' +
    'P.S. in pounds (P.S.x10 = total in pounds). For Example: A character\n' +
    'with a P.S. of 9 can carry 90 pounds (40.5 kg). A character with a P.S.\n' +
    'of 15 can carry 150 pounds (67.5 kg).\n' +
    'Strong characters, with a P.S. of 17 or higher, can carry 20 times\n' +
    'their P.S. in pounds.';

  const out = reflowArchivalText(raw);
  assert.equal(
    out,
    'Normal characters, with a P.S. of 3 to 16, can carry 10 times their P.S. in pounds (P.S.x10 = total in pounds). For Example: A character with a P.S. of 9 can carry 90 pounds (40.5 kg). A character with a P.S. of 15 can carry 150 pounds (67.5 kg). Strong characters, with a P.S. of 17 or higher, can carry 20 times their P.S. in pounds.',
  );
});
