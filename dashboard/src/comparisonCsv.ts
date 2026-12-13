export interface ComparisonRow {
  policy: string;
  scenario: string;
  seed: number | null;
  waiting_time_s: number;
  time_loss_s: number;
  source: string;
}

function splitCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let field = "";
  let quoted = false;
  const source = text.replace(/\r\n?/g, "\n");

  for (let index = 0; index < source.length; index += 1) {
    const character = source[index];
    if (character === '"') {
      if (quoted && source[index + 1] === '"') {
        field += '"';
        index += 1;
      } else {
        quoted = !quoted;
      }
    } else if (character === "," && !quoted) {
      row.push(field);
      field = "";
    } else if (character === "\n" && !quoted) {
      row.push(field);
      if (row.some((cell) => cell.trim().length > 0)) rows.push(row);
      row = [];
      field = "";
    } else {
      field += character;
    }
  }

  if (quoted) throw new Error("CSV contains an unterminated quoted field.");
  row.push(field);
  if (row.some((cell) => cell.trim().length > 0)) rows.push(row);
  return rows;
}

function numberField(
  row: string[],
  index: number,
  fieldName: string,
  rowNumber: number,
): number {
  const value = row[index]?.trim() ?? "";
  const parsed = Number(value);
  if (value.length === 0 || !Number.isFinite(parsed) || parsed < 0) {
    throw new Error(`Row ${rowNumber}: ${fieldName} must be a non-negative number.`);
  }
  return parsed;
}

export function parseComparisonCsv(
  text: string,
  source: string,
): ComparisonRow[] {
  const records = splitCsv(text);
  if (records.length < 2) throw new Error("CSV has no result rows.");
  const headers = records[0].map((header) =>
    header.trim().replace(/^\uFEFF/, "").toLowerCase(),
  );
  const policyIndex = headers.indexOf("policy");
  const waitingIndex = headers.indexOf("waiting_time_s");
  const timeLossIndex = headers.indexOf("time_loss_s");
  const scenarioIndex = headers.indexOf("scenario");
  const seedIndex = headers.indexOf("seed");

  if (policyIndex < 0 || waitingIndex < 0 || timeLossIndex < 0) {
    throw new Error(
      "CSV header must include policy, waiting_time_s, and time_loss_s.",
    );
  }

  return records.slice(1).map((record, index) => {
    const policy = record[policyIndex]?.trim() ?? "";
    if (!policy) throw new Error(`Row ${index + 2}: policy is required.`);
    const seedText = seedIndex < 0 ? "" : record[seedIndex]?.trim() ?? "";
    const seed = seedText.length === 0 ? null : Number(seedText);
    if (seed !== null && (!Number.isInteger(seed) || seed < 0)) {
      throw new Error(`Row ${index + 2}: seed must be a non-negative integer.`);
    }

    return {
      policy,
      scenario:
        scenarioIndex < 0
          ? "unspecified"
          : record[scenarioIndex]?.trim() || "unspecified",
      seed,
      waiting_time_s: numberField(
        record,
        waitingIndex,
        "waiting_time_s",
        index + 2,
      ),
      time_loss_s: numberField(
        record,
        timeLossIndex,
        "time_loss_s",
        index + 2,
      ),
      source,
    };
  });
}

export interface PolicySummary {
  policy: string;
  waiting_time_s: number;
  time_loss_s: number;
  sample_count: number;
}

export function summarizeByPolicy(rows: ComparisonRow[]): PolicySummary[] {
  const groups = new Map<string, ComparisonRow[]>();
  for (const row of rows) {
    const group = groups.get(row.policy) ?? [];
    group.push(row);
    groups.set(row.policy, group);
  }

  return [...groups]
    .map(([policy, samples]) => ({
      policy,
      waiting_time_s:
        samples.reduce((sum, row) => sum + row.waiting_time_s, 0) /
        samples.length,
      time_loss_s:
        samples.reduce((sum, row) => sum + row.time_loss_s, 0) /
        samples.length,
      sample_count: samples.length,
    }))
    .sort((left, right) => left.policy.localeCompare(right.policy));
}

export interface ScenarioPolicySummary {
  policy: string;
  scenario: string;
  seed_ids: number[];
  waiting_time_mean_s: number;
  waiting_time_std_s: number | null;
  time_loss_mean_s: number;
  time_loss_std_s: number | null;
}

function mean(values: number[]): number {
  return values.reduce((sum, value) => sum + value, 0) / values.length;
}

function sampleStandardDeviation(values: number[], average: number): number | null {
  if (values.length < 2) return null;
  const squaredDifference = values.reduce(
    (sum, value) => sum + (value - average) ** 2,
    0,
  );
  return Math.sqrt(squaredDifference / (values.length - 1));
}

export function summarizeByScenarioAndPolicy(
  rows: ComparisonRow[],
): ScenarioPolicySummary[] {
  const groups = new Map<string, ComparisonRow[]>();
  for (const row of rows) {
    if (row.seed === null) continue;
    const key = `${row.scenario}\u0000${row.policy}`;
    const group = groups.get(key) ?? [];
    group.push(row);
    groups.set(key, group);
  }

  return [...groups]
    .map(([, samples]) => {
      const waitingTimes = samples.map((row) => row.waiting_time_s);
      const timeLosses = samples.map((row) => row.time_loss_s);
      const waitingMean = mean(waitingTimes);
      const timeLossMean = mean(timeLosses);
      return {
        policy: samples[0].policy,
        scenario: samples[0].scenario,
        seed_ids: [...new Set(
          samples.flatMap((row) => row.seed === null ? [] : [row.seed]),
        )].sort(
          (left, right) => left - right,
        ),
        waiting_time_mean_s: waitingMean,
        waiting_time_std_s: sampleStandardDeviation(waitingTimes, waitingMean),
        time_loss_mean_s: timeLossMean,
        time_loss_std_s: sampleStandardDeviation(timeLosses, timeLossMean),
      };
    })
    .sort(
      (left, right) =>
        left.scenario.localeCompare(right.scenario) ||
        left.policy.localeCompare(right.policy),
    );
}

export function findDuplicateSeedSamples(rows: ComparisonRow[]): string[] {
  const seen = new Set<string>();
  const duplicates = new Set<string>();
  for (const row of rows) {
    if (row.seed === null) continue;
    const key = `${row.scenario}\u0000${row.policy}\u0000${row.seed}`;
    if (seen.has(key)) {
      duplicates.add(`${row.scenario} / ${row.policy} / seed ${row.seed}`);
    } else {
      seen.add(key);
    }
  }
  return [...duplicates];
}
