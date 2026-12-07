import assert from 'node:assert/strict';
import test from 'node:test';
import { parseAttributesStrip, parseStructuredBlocks } from '../web/src/utils/structuredText.ts';

test('splits embedded mechanical labels into scannable field blocks', () => {
  const raw =
    'A fierce winged predator of the Baalgor Wastelands. Bonuses: +2 to strike, +3 to parry. Note: Vulnerable to cold.';
  const blocks = parseStructuredBlocks(raw);
  assert.equal(blocks.length, 3);
  assert.deepEqual(blocks[0], {
    kind: 'paragraph',
    text: 'A fierce winged predator of the Baalgor Wastelands.',
  });
  assert.deepEqual(blocks[1], {
    kind: 'field',
    label: 'Bonuses',
    value: '+2 to strike, +3 to parry.',
  });
  assert.deepEqual(blocks[2], {
    kind: 'field',
    label: 'Note',
    value: 'Vulnerable to cold.',
  });
});

test('parses bullet lists with bold lead-in labels and pipe-separated tables', () => {
  const raw = [
    '• Nightvision: 60 feet.',
    '• Bio-Regeneration: 1D6 S.D.C. per melee.',
    '',
    'Level | XP Required | Title',
    '1 | 0 | Novice',
    '2 | 2,100 | Apprentice',
  ].join('\n');
  const blocks = parseStructuredBlocks(raw);
  assert.equal(blocks[0].kind, 'list');
  if (blocks[0].kind === 'list') {
    assert.equal(blocks[0].items.length, 2);
    assert.equal(blocks[0].items[0].label, 'Nightvision');
    assert.equal(blocks[0].items[0].text, '60 feet.');
  }
  assert.equal(blocks[1].kind, 'table');
  if (blocks[1].kind === 'table') {
    assert.deepEqual(blocks[1].headers, ['Level', 'XP Required', 'Title']);
    assert.equal(blocks[1].rows.length, 2);
  }
});

test('orders Palladium attributes canonically in parseAttributesStrip', () => {
  const strip = parseAttributesStrip(
    JSON.stringify({ Spd: '3D6', IQ: '3D6+2', ps: '4D6', PE: '3D6', ME: '3D6' }),
  );
  assert.deepEqual(
    strip.map((x) => x.key),
    ['I.Q.', 'M.E.', 'P.S.', 'P.E.', 'Spd.'],
  );
  assert.equal(strip[0].value, '3D6+2');
});

test('handles empty and malformed attribute inputs safely', () => {
  assert.deepEqual(parseAttributesStrip(null), []);
  assert.deepEqual(parseAttributesStrip(''), []);
  assert.deepEqual(parseAttributesStrip('{not-json'), []);
  assert.deepEqual(parseStructuredBlocks(''), []);
});

test('preserves blank corner header cell on leading-pipe tables (Attribute Bonus Chart)', () => {
  const raw = [
    'ATTRIBUTE BONUS CHART',
    '| 16 | 17 | 18 | 19 | 20',
    'I.Q. add to all skills | +2% | +3% | +4% | +5% | +6%',
    'P.S. Hand to Hand damage | +1 | +2 | +3 | +4 | +5',
  ].join('\n');
  const blocks = parseStructuredBlocks(raw);
  const tbl = blocks.find((b) => b.kind === 'table');
  assert.ok(tbl && tbl.kind === 'table', 'Expected parsed table block');
  assert.deepEqual(tbl.headers, ['', '16', '17', '18', '19', '20']);
  assert.equal(tbl.rows[0].length, 6);
  assert.equal(tbl.rows[0][0], 'I.Q. add to all skills');
  assert.equal(tbl.rows[0][1], '+2%');
  assert.equal(tbl.rows[1][1], '+1');

  // Outer-bordered GFM table still unwraps cleanly without phantom empty edges
  const gfm = ['| Stat | Value |', '| --- | --- |', '| A.R. | 16 |'].join('\n');
  const gfmBlocks = parseStructuredBlocks(gfm);
  assert.equal(gfmBlocks[0].kind, 'table');
  if (gfmBlocks[0].kind === 'table') {
    assert.deepEqual(gfmBlocks[0].headers, ['Stat', 'Value']);
    assert.deepEqual(gfmBlocks[0].rows, [['A.R.', '16']]);
  }
});
