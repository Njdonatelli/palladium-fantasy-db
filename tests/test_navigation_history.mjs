import test from 'node:test';
import assert from 'node:assert/strict';
import {
  canGoBack,
  canGoForward,
  createHistory,
  getCurrentLocation,
  jumpHistory,
  locationToHash,
  makeLocation,
  parseHashToLocation,
  pushLocation,
  replaceCurrentLocation,
  stepHistory,
  updateCurrentLabel,
} from '../web/src/utils/navigationHistory.ts';

test('hash parsing and serialization round-trip all views, slugs, and rule tools', () => {
  const cases = [
    '#/dashboard',
    '#/spells',
    '#/spells/blinding-flash-invocation',
    '#/issues/PF-ISS-014',
    '#/rules/tool/roller',
    '#/rules/tool/skill-calc',
  ];
  for (const h of cases) {
    const loc = parseHashToLocation(h);
    assert.equal(locationToHash(loc), h);
  }
  assert.equal(parseHashToLocation('').view, 'dashboard');
  assert.equal(parseHashToLocation('#/nonexistent/foo').view, 'dashboard');
});

test('push, back, forward, branch truncation, and duplicate suppression', () => {
  let h = createHistory(makeLocation('dashboard'));
  assert.equal(canGoBack(h), false);
  assert.equal(canGoForward(h), false);

  h = pushLocation(h, makeLocation('spells'));
  h = pushLocation(h, makeLocation('spells', 'blinding-flash-invocation', 'codex', 'Blinding Flash'));
  // Pushing identical location does not grow stack
  const beforeDup = h.entries.length;
  h = pushLocation(h, makeLocation('spells', 'blinding-flash-invocation', 'codex', 'Blinding Flash'));
  assert.equal(h.entries.length, beforeDup);
  assert.equal(h.index, 2);
  assert.equal(canGoBack(h), true);
  assert.equal(canGoForward(h), false);

  // Step back twice
  h = stepHistory(h, -1);
  assert.equal(getCurrentLocation(h).view, 'spells');
  assert.equal(getCurrentLocation(h).slug, null);
  assert.equal(canGoForward(h), true);

  h = stepHistory(h, -1);
  assert.equal(getCurrentLocation(h).view, 'dashboard');
  assert.equal(canGoBack(h), false);

  // Step forward once, then branch to Issues — forward entry ('Blinding Flash') is trimmed
  h = stepHistory(h, 1);
  h = pushLocation(h, makeLocation('issues', 'PF-ISS-014'));
  assert.equal(h.entries.length, 3);
  assert.equal(getCurrentLocation(h).slug, 'PF-ISS-014');
  assert.equal(canGoForward(h), false);

  // Jump directly back to index 0
  h = jumpHistory(h, 0);
  assert.equal(getCurrentLocation(h).view, 'dashboard');
  assert.equal(canGoForward(h), true);
});

test('ring buffer cap and label hydration preserve history integrity', () => {
  let h = createHistory(makeLocation('dashboard'));
  for (let i = 1; i <= 10; i++) {
    h = pushLocation(h, makeLocation('spells', `spell-${i}`), 5);
  }
  assert.equal(h.entries.length, 5);
  assert.equal(h.index, 4);
  assert.equal(h.entries[0].slug, 'spell-6');
  assert.equal(getCurrentLocation(h).slug, 'spell-10');

  h = updateCurrentLabel(h, 'Call Lightning');
  assert.equal(getCurrentLocation(h).label, 'Call Lightning');

  // replaceCurrentLocation swaps current slot in-place without adding an extra back step
  let r = createHistory(makeLocation('dashboard'));
  r = pushLocation(r, makeLocation('spells'));
  r = replaceCurrentLocation(r, makeLocation('spells', 'armor-of-ithan', 'codex', 'Armor of Ithan'));
  assert.equal(r.entries.length, 2);
  assert.equal(getCurrentLocation(r).label, 'Armor of Ithan');
  r = stepHistory(r, -1);
  assert.equal(getCurrentLocation(r).view, 'dashboard');
});
