// Golden-data generator: runs upstream git-hours logic verbatim and emits
// test cases for the Python port. Requires Node; NOT used by CI — run manually
// to regenerate tests/data/estimate_goldens.json:
//
//   node tests/js/parity_harness.js > tests/data/estimate_goldens.json
//
// The algorithm block below is copied unmodified from kimmobrunfeldt/git-hours
// src/index.js @ c589eea5174ee6439b68b4b437e443e7b6e4bf7b (estimateHours and
// the grouping code from main()), with lodash shims for take/reduce/groupBy/
// map/sortBy/omit. Upstream receives Date objects built from integer-second
// timestamps (git's native resolution), so all ms values here are x * 1000.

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

// ---- upstream estimateHours with ONE documented deviation (see below) ----
// Upstream credits first_commit_addition only to sessions CLOSED by a big
// gap (k−1 per author), contradicting its own README/step-3 diagram ("the
// first commit of a session" is compensated). We credit every session (k).
// Everything else is verbatim; the deviation is the marked line.
let config = {};
function estimateHours(dates) {
  if (dates.length < 2) {
    return 0;
  }

  // Oldest commit first, newest last
  const sortedDates = dates.sort((a, b) => a - b);
  const allButLast = _.take(sortedDates, sortedDates.length - 1);

  let totalHours = _.reduce(
    allButLast,
    (hours, date, index) => {
      const nextDate = sortedDates[index + 1];
      const diffInMinutes = (nextDate - date) / 1000 / 60;

      // Check if commits are counted to be in same coding session
      if (diffInMinutes < config.maxCommitDiffInMinutes) {
        return hours + diffInMinutes / 60;
      }

      // The date difference is too big to be inside single coding session
      // The work of first commit of a session cannot be seen in git history,
      // so we make a blunt estimate of it
      return hours + config.firstCommitAdditionInMinutes / 60;
    },
    0
  );

  totalHours += config.firstCommitAdditionInMinutes / 60; // deviation: every session credited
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

// 220 random hour-estimation cases across option combos.
for (let i = 0; i < 220; i += 1) {
  const d = [120, 120, 60, 1, 0, 240][Math.floor(random() * 6)];
  const a = [120, 300, 0, 45, 600][Math.floor(random() * 5)];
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
  [[BASE, BASE + 30 * 60], 120, 300],
  [[BASE, BASE], 120, 120],
  [[BASE], 120, 120],
  [[], 120, 120],
  [[BASE, BASE + 24 * 3600, BASE + 48 * 3600], 60, 150],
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
  const a = [120, 300][Math.floor(random() * 2)];
  groupCases.push({
    commits,
    email_aliases: aliases,
    max_commit_diff_minutes: d,
    first_commit_add_minutes: a,
    expected: groupWorks(commits, aliases, d, a),
  });
}

console.log(JSON.stringify({ hours_cases: cases, group_cases: groupCases }, null, 1));
