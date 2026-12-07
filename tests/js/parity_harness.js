// Golden-data generator: runs the corrected session-model reference (see
// estimateHours below; grouping logic from upstream main()) and emits test
// cases for the Python port. Requires Node; NOT used by CI — run manually
// to regenerate tests/data/estimate_goldens.json:
//
//   node tests/js/parity_harness.js > tests/data/estimate_goldens.json
//
// Lineage: kimmobrunfeldt/git-hours src/index.js @ c589eea5174ee6439b68b4b437e443e7b6e4bf7b
// (README-described model; see AGENTS.md §5.2 for where upstream's own code
// deviated from its docs and how we corrected it). Upstream receives Date
// objects built from integer-second timestamps (git's native resolution),
// so all ms values here are x * 1000.

const _ = {
  take: (arr, n) => arr.slice(0, n),
  reduce: (arr, fn, init) => arr.reduce(fn, init),
  each: (arr, fn) => arr.forEach(fn),
  groupBy: (arr, fn) => {
    const out = {};
    for (const item of arr) {
      const key = fn(item);
      (out[key] = out[key] || []).push(item);
    }
    return out;
  },
  map: (obj, fn) => Object.keys(obj).map((key) => fn(obj[key], key)),
  sortBy: (arr, key) =>
    [...arr].sort((a, b) => (a[key] < b[key] ? -1 : a[key] > b[key] ? 1 : 0)),
  omit: (obj, key) => {
    const { [key]: _omit, ...rest } = obj;
    return rest;
  },
};

// ---- reference session model (see AGENTS.md §5.2) ----
// Implements the coding-session model as upstream's README/diagrams
// describe it: sessions detected by strict "<" gaps, durations counted,
// every session credited first_commit_addition_in_minutes. Upstream's
// 2015-era code deviated from its own docs (k-1 credits; <2 commits -> 0),
// so this function is NOT the verbatim upstream code — it is the corrected
// reference, float-operation-ordered to match the Python implementation
// bit-for-bit ((last-first)/1000/60 per session, sum, one division, round).
let config = {};
function estimateHours(dates) {
  if (config.firstCommitAdditionInMinutes > config.maxCommitDiffInMinutes) {
    throw new Error("first-commit-add must not exceed max-commit-diff");
  }
  if (dates.length === 0) {
    return 0;
  }

  // Oldest commit first, newest last
  const sortedDates = [...dates].sort((a, b) => a - b);

  // Detect sessions: a gap >= threshold starts a new one.
  const sessions = [[sortedDates[0]]];
  for (let i = 1; i < sortedDates.length; i += 1) {
    const diffInMinutes = (sortedDates[i] - sortedDates[i - 1]) / 1000 / 60;
    if (diffInMinutes < config.maxCommitDiffInMinutes) {
      sessions[sessions.length - 1].push(sortedDates[i]);
    } else {
      sessions.push([sortedDates[i]]);
    }
  }

  // Session durations + one warm-up credit per session.
  let sessionMinutes = 0;
  for (const session of sessions) {
    sessionMinutes += (session[session.length - 1] - session[0]) / 1000 / 60;
  }
  const totalHours =
    (sessionMinutes + config.firstCommitAdditionInMinutes * sessions.length) / 60;

  return Math.round(totalHours);
}

// ---- upstream grouping from main(), adapted to take commit objects ----
// NOTE: emits upstream's FLAT shape (email keys + "total" siblings); the
// Python port intentionally nests under {"authors", "total"} (AGENTS.md §6)
// and the parity test translates before comparing.
function groupWorks(commits, aliases, maxCommitDiffInMinutes, firstCommitAdditionInMinutes) {
  config = { maxCommitDiffInMinutes, firstCommitAdditionInMinutes, emailAliases: aliases };
  const commitsByEmail = _.groupBy(commits, (commit) => {
    let email = commit.email || 'unknown';
    if (config.emailAliases !== undefined && config.emailAliases[email] !== undefined) {
      email = config.emailAliases[email];
    }
    return email;
  });

  const authorWorks = _.map(commitsByEmail, (authorCommits, authorEmail) => ({
    email: authorEmail,
    name: authorCommits[0].name,
    hours: estimateHours(authorCommits.map((c) => new Date(c.seconds * 1000))),
    commits: authorCommits.length,
  }));

  const sortedWork = {};
  _.each(_.sortBy(authorWorks, 'hours'), (authorWork) => {
    sortedWork[authorWork.email] = _.omit(authorWork, 'email');
  });
  const totalHours = _.reduce(
    Object.values(sortedWork),
    (sum, authorWork) => sum + authorWork.hours,
    0
  );
  sortedWork.total = { hours: totalHours, commits: commits.length };
  return sortedWork;
}

// ---- deterministic PRNG (mulberry32) so regeneration is reproducible ----
function rng(seed) {
  return function () {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const cases = [];
const random = rng(20261207);
const BASE = 1767225600; // 2026-01-01T00:00:00Z in integer seconds

// 220 random hour-estimation cases across valid option combos
// (first-commit-add never exceeds max-commit-diff, §4/§5.2).
for (let i = 0; i < 220; i += 1) {
  const d = [120, 120, 180, 60, 240, 300, 30, 1, 0][Math.floor(random() * 9)];
  const a = Math.floor(random() * (d + 1));
  const n = 1 + Math.floor(random() * 14);
  let cursor = BASE + Math.floor(random() * 100000);
  const seconds = [cursor];
  for (let k = 1; k < n; k += 1) {
    cursor += Math.floor(random() * 40000);
    seconds.push(cursor);
  }
  config = { maxCommitDiffInMinutes: d, firstCommitAdditionInMinutes: a };
  cases.push({
    seconds,
    max_commit_diff_minutes: d,
    first_commit_add_minutes: a,
    expected: estimateHours(seconds.map((s) => new Date(s * 1000))),
  });
}

// Explicit boundary cases: exact-threshold gaps and .5 roundings.
const boundarySpecs = [
  [[BASE, BASE + 120 * 60], 120, 120],
  [[BASE, BASE + 119], 120, 120],
  [[BASE, BASE + 121], 120, 120],
  [[BASE, BASE + 90 * 60, BASE + 150 * 60], 120, 120], // 0.5h session + break
  [[BASE, BASE + 150 * 60, BASE + 151 * 60], 120, 120], // break + 1min session tail
  [[BASE, BASE + 30 * 60], 300, 300], // 30min session with big credit: 5.5 -> half-up
  [[BASE, BASE], 120, 120],
  [[BASE], 120, 120], // lone commit: one zero-length credited session
  [[], 120, 120], // no commits: no sessions
  [[BASE, BASE + 24 * 3600, BASE + 48 * 3600], 150, 150], // 3 sessions, 2.5h each
];
for (const [seconds, d, a] of boundarySpecs) {
  config = { maxCommitDiffInMinutes: d, firstCommitAdditionInMinutes: a };
  cases.push({
    seconds,
    max_commit_diff_minutes: d,
    first_commit_add_minutes: a,
    expected: estimateHours(seconds.map((s) => new Date(s * 1000))),
  });
}

// 40 random grouping scenarios (emails, aliases, names, tie orderings).
const groupCases = [];
const people = ['a@x.com', 'b@x.com', 'c@x.com', '', 'dup@x.com'];
for (let i = 0; i < 40; i += 1) {
  const n = 1 + Math.floor(random() * 20);
  const commits = [];
  for (let k = 0; k < n; k += 1) {
    commits.push({
      sha: `sha${i}-${k}`,
      seconds: BASE + Math.floor(random() * 100000),
      email: people[Math.floor(random() * people.length)],
      name: `Name-${k}`,
    });
  }
  const useAliases = random() < 0.5;
  const aliases = useAliases ? { 'dup@x.com': 'a@x.com', '': 'empty@x.com' } : {};
  const d = [120, 60][Math.floor(random() * 2)];
  const a = Math.floor(random() * (d + 1)); // valid per §4 credit constraint
  groupCases.push({
    commits,
    email_aliases: aliases,
    max_commit_diff_minutes: d,
    first_commit_add_minutes: a,
    expected: groupWorks(commits, aliases, d, a),
  });
}

console.log(JSON.stringify({ hours_cases: cases, group_cases: groupCases }, null, 1));
