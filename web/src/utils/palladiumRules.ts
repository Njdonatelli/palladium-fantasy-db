// Authentic Palladium Fantasy RPG 2nd Edition Attribute & Skill Mechanics
// Verified verbatim against B01 Main Book (2017 PDF):
// - Exceptional dice rules: M-0050 (p.14)
// - Attribute Bonus Chart & Speed: M-0052 (p.16)
// - P.S. Carry/Lift rules: M-0053 (p.17)
// - Playable Races Attribute Dice: M-0325..M-0347 (pp.289-311)

export type AttrKey = 'IQ' | 'ME' | 'MA' | 'PS' | 'PP' | 'PE' | 'PB' | 'Spd';

export interface RaceDiceTemplate {
  id: string;
  name: string;
  sourceRef: string;
  masterPage: number;
  dice: Record<AttrKey, string>;
}

export const RACE_DICE_TEMPLATES: RaceDiceTemplate[] = [
  {
    id: 'human',
    name: 'Human',
    sourceRef: 'B01 · M-0325',
    masterPage: 325,
    dice: { IQ: '3D6', ME: '3D6', MA: '3D6', PS: '3D6', PP: '3D6', PE: '3D6', PB: '3D6', Spd: '3D6' },
  },
  {
    id: 'elf',
    name: 'Elf',
    sourceRef: 'B01 · M-0327',
    masterPage: 327,
    dice: { IQ: '3D6+1', ME: '3D6', MA: '2D6', PS: '3D6', PP: '4D6', PE: '3D6', PB: '5D6', Spd: '3D6' },
  },
  {
    id: 'dwarf',
    name: 'Dwarf',
    sourceRef: 'B01 · M-0329',
    masterPage: 329,
    dice: { IQ: '3D6', ME: '3D6', MA: '2D6', PS: '4D6+6', PP: '3D6', PE: '4D6', PB: '2D6+2', Spd: '2D6' },
  },
  {
    id: 'gnome',
    name: 'Gnome',
    sourceRef: 'B01 · M-0330',
    masterPage: 330,
    dice: { IQ: '3D6', ME: '1D6+6', MA: '3D6+4', PS: '1D6+4', PP: '4D6', PE: '3D6+6', PB: '4D6', Spd: '2D6' },
  },
  {
    id: 'kobold',
    name: 'Kobold',
    sourceRef: 'B01 · M-0334',
    masterPage: 334,
    dice: { IQ: '3D6', ME: '2D6', MA: '3D6', PS: '3D6+3', PP: '3D6', PE: '3D6', PB: '1D6+6', Spd: '3D6' },
  },
  {
    id: 'goblin',
    name: 'Goblin',
    sourceRef: 'B01 · M-0336',
    masterPage: 336,
    dice: { IQ: '2D6', ME: '3D6', MA: '2D6', PS: '3D6', PP: '3D6+6', PE: '3D6', PB: '2D6', Spd: '3D6' },
  },
  {
    id: 'orc',
    name: 'Orc',
    sourceRef: 'B01 · M-0339',
    masterPage: 339,
    dice: { IQ: '2D6', ME: '2D6', MA: '3D6', PS: '3D6+8', PP: '3D6', PE: '3D6+2', PB: '2D6', Spd: '3D6' },
  },
  {
    id: 'ogre',
    name: 'Ogre',
    sourceRef: 'B01 · M-0342',
    masterPage: 342,
    dice: { IQ: '3D6', ME: '3D6', MA: '2D6', PS: '4D6+4', PP: '3D6', PE: '3D6+6', PB: '2D6', Spd: '3D6' },
  },
  {
    id: 'troll',
    name: 'Troll',
    sourceRef: 'B01 · M-0344',
    masterPage: 344,
    dice: { IQ: '3D6', ME: '2D6', MA: '2D6', PS: '4D6+10', PP: '4D6', PE: '3D6+6', PB: '1D6+4', Spd: '2D6' },
  },
  {
    id: 'changeling',
    name: 'Changeling',
    sourceRef: 'B01 · M-0345',
    masterPage: 345,
    dice: { IQ: '3D6', ME: '4D6+6', MA: '4D6', PS: '3D6', PP: '3D6', PE: '2D6', PB: '2D6', Spd: '2D6' },
  },
  {
    id: 'wolfen',
    name: 'Wolfen',
    sourceRef: 'B01 · M-0347',
    masterPage: 347,
    dice: { IQ: '3D6', ME: '3D6', MA: '2D6', PS: '4D6+1', PP: '3D6', PE: '3D6', PB: '3D6', Spd: '4D6' },
  },
];

export const ATTR_LABELS: Record<AttrKey, { short: string; full: string }> = {
  IQ: { short: 'I.Q.', full: 'Intelligence Quotient' },
  ME: { short: 'M.E.', full: 'Mental Endurance' },
  MA: { short: 'M.A.', full: 'Mental Affinity' },
  PS: { short: 'P.S.', full: 'Physical Strength' },
  PP: { short: 'P.P.', full: 'Physical Prowess' },
  PE: { short: 'P.E.', full: 'Physical Endurance' },
  PB: { short: 'P.B.', full: 'Physical Beauty' },
  Spd: { short: 'Spd', full: 'Speed' },
};

export interface RolledAttribute {
  key: AttrKey;
  formula: string;
  baseDice: number[];
  flatBonus: number;
  baseTotal: number;
  exceptionalDice: number[];
  total: number;
  bonusText: string;
}

function rollDie(sides: number): number {
  return Math.floor(Math.random() * sides) + 1;
}

export function parseAndRollDice(formula: string, allowExceptional: boolean): Omit<RolledAttribute, 'key' | 'bonusText'> {
  const match = formula.trim().toUpperCase().match(/^(\d+)D(\d+)(?:\+(\d+))?$/);
  const count = match ? Number(match[1]) : 3;
  const sides = match ? Number(match[2]) : 6;
  const flatBonus = match && match[3] ? Number(match[3]) : 0;

  const baseDice: number[] = [];
  for (let i = 0; i < count; i += 1) {
    baseDice.push(rollDie(sides));
  }
  const naturalSum = baseDice.reduce((acc, n) => acc + n, 0);
  const baseTotal = naturalSum + flatBonus;

  const exceptionalDice: number[] = [];
  // Verbatim Palladium Fantasy 2e rule (B01 M-0050, p.14):
  // - 3D6 natural 16, 17, or 18: roll +1D6; if that bonus die rolls 6, roll +1D6 once more (no further rolls).
  // - 2D6 natural 12: roll +1D6 (non-exploding, one die only).
  // - 4D6, 5D6, 6D6 (and 1D6): NEVER roll additional bonus dice even on exceptional rolls.
  if (allowExceptional && sides === 6) {
    if (count === 3 && naturalSum >= 16) {
      const firstBonus = rollDie(6);
      exceptionalDice.push(firstBonus);
      if (firstBonus === 6) {
        exceptionalDice.push(rollDie(6));
      }
    } else if (count === 2 && naturalSum === 12) {
      exceptionalDice.push(rollDie(6));
    }
  }

  const total = baseTotal + exceptionalDice.reduce((acc, n) => acc + n, 0);
  return {
    formula,
    baseDice,
    flatBonus,
    baseTotal,
    exceptionalDice,
    total,
  };
}

// Palladium Fantasy 2e Attribute Bonus Chart (B01 M-0052, p.16)
export function getIqSkillBonus(iq: number): number {
  if (iq < 16) return 0;
  return iq - 14; // 16 -> +2%, 17 -> +3%, ..., 30 -> +16%
}

export function getAttributeBonusText(key: AttrKey, value: number): string {
  switch (key) {
    case 'IQ': {
      const bonus = getIqSkillBonus(value);
      return bonus > 0 ? `+${bonus}% one-time to all skills` : 'No bonus';
    }
    case 'ME': {
      if (value < 16) return 'No bonus';
      const psionicSave = Math.floor((value - 14) / 2); // 16-17:+1, 18-19:+2, 20-21:+3, ..., 30:+8
      const insanitySave = value >= 20 ? value - 17 : Math.floor((value - 14) / 2); // 20:+3, 21:+4, ..., 30:+13
      if (psionicSave === insanitySave) {
        return `+${psionicSave} save vs. psionics & insanity`;
      }
      return `+${psionicSave} vs. psionics · +${insanitySave} vs. insanity`;
    }
    case 'MA': {
      if (value < 16) return 'No bonus';
      const table: Record<number, number> = {
        16: 40, 17: 45, 18: 50, 19: 55, 20: 60, 21: 65, 22: 70, 23: 75, 24: 80, 25: 84, 26: 88, 27: 92, 28: 94, 29: 96, 30: 97,
      };
      const pct = value >= 30 ? 97 : table[value] ?? 40;
      return `${pct}% Trust / Intimidate`;
    }
    case 'PS': {
      // B01 M-0053 (p.17): P.S. 3-16 carries 10x P.S. in lbs; P.S. 17+ carries 20x P.S. in lbs.
      const carryLbs = value >= 17 ? value * 20 : value * 10;
      if (value < 16) return `Carry ${carryLbs} lbs (no dmg bonus)`;
      const dmg = value - 15;
      return `+${dmg} H2H dmg · Carry ${carryLbs} lbs`;
    }
    case 'PP': {
      if (value < 16) return 'No combat bonus';
      const bonus = Math.floor((value - 14) / 2);
      return `+${bonus} strike, parry & dodge`;
    }
    case 'PE': {
      if (value < 16) return 'No save bonus';
      const comaTable: Record<number, number> = {
        16: 4, 17: 5, 18: 6, 19: 8, 20: 10, 21: 12, 22: 14, 23: 16, 24: 18, 25: 20, 26: 22, 27: 24, 28: 26, 29: 28, 30: 30,
      };
      const coma = value >= 30 ? 30 : comaTable[value] ?? 4;
      const save = Math.floor((value - 14) / 2);
      return `+${coma}% coma/death · +${save} vs. magic/poison`;
    }
    case 'PB': {
      if (value < 16) return 'No bonus';
      const table: Record<number, number> = {
        16: 30, 17: 35, 18: 40, 19: 45, 20: 50, 21: 55, 22: 60, 23: 65, 24: 70, 25: 75, 26: 80, 27: 83, 28: 86, 29: 90, 30: 92,
      };
      const pct = value >= 30 ? 92 : table[value] ?? 30;
      return `${pct}% Charm / Impress`;
    }
    case 'Spd': {
      // B01 M-0052 (p.16): Spd x 20 yards per minute -> Spd x 5 yards (15 ft) per 15-sec melee round.
      const yardsPerMinute = value * 20;
      const yardsPerMelee = value * 5;
      const ftPerMelee = value * 15;
      const mph = ((yardsPerMinute * 3 * 60) / 5280).toFixed(1);
      return `${ftPerMelee} ft/melee (${yardsPerMelee} yd · ${yardsPerMinute} yd/min · ~${mph} mph)`;
    }
  }
}

export function rollFullCharacter(race: RaceDiceTemplate, allowExceptional: boolean): RolledAttribute[] {
  const keys: AttrKey[] = ['IQ', 'ME', 'MA', 'PS', 'PP', 'PE', 'PB', 'Spd'];
  return keys.map((key) => {
    const rolled = parseAndRollDice(race.dice[key], allowExceptional);
    return {
      key,
      ...rolled,
      bonusText: getAttributeBonusText(key, rolled.total),
    };
  });
}

export interface SkillCalculation {
  rawTotal: number;
  rectifiedTotal: number;
  effectiveTotal: number;
  wasCapped: boolean;
  levelGain: number;
}

export function calculateSkillPct(params: {
  basePct: number;
  perLevelPct: number;
  level: number;
  occBonus: number;
  iqBonus: number;
  mode: 'raw' | 'rectified';
}): SkillCalculation {
  const safeLevel = Math.max(1, Math.min(20, Math.floor(params.level)));
  const levelGain = params.perLevelPct * (safeLevel - 1);
  const rawTotal = params.basePct + levelGain + params.occBonus + params.iqBonus;
  // Palladium 2e standard cap is 98% (1e had inconsistent 98%/99%/100%+ wording across books)
  const rectifiedTotal = Math.min(98, Math.max(1, rawTotal));
  const effectiveTotal = params.mode === 'rectified' ? rectifiedTotal : Math.max(1, rawTotal);
  return {
    rawTotal,
    rectifiedTotal,
    effectiveTotal,
    wasCapped: rawTotal > 98,
    levelGain,
  };
}
