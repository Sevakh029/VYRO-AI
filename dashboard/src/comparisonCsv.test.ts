import { describe, expect, it } from "vitest";
import {
  findDuplicateSeedSamples,
  parseComparisonCsv,
  summarizeByPolicy,
  summarizeByScenarioAndPolicy,
} from "./comparisonCsv";

describe("comparison CSV", () => {
  it("parses quoted values, optional scenario and seed, and summarizes by policy", () => {
    const rows = parseComparisonCsv(
      '\uFEFFpolicy,scenario,seed,waiting_time_s,time_loss_s\r\n' +
        '"VYRO, adaptive",heavy,100,12.5,20\r\n' +
        '"VYRO, adaptive",heavy,101,15.5,24\r\n' +
        "Webster,normal,100,18,30\r\n",
      "results/run.csv",
    );

    expect(rows[0]).toMatchObject({
      policy: "VYRO, adaptive",
      scenario: "heavy",
      seed: 100,
      source: "results/run.csv",
    });
    expect(summarizeByPolicy(rows)).toEqual([
      {
        policy: "VYRO, adaptive",
        waiting_time_s: 14,
        time_loss_s: 22,
        sample_count: 2,
      },
      {
        policy: "Webster",
        waiting_time_s: 18,
        time_loss_s: 30,
        sample_count: 1,
      },
    ]);
  });

  it("reports missing headers, malformed numbers, and unterminated quotes", () => {
    expect(() => parseComparisonCsv("policy,waiting_time_s\nA,2", "bad.csv"))
      .toThrow(/header must include/);
    expect(() =>
      parseComparisonCsv(
        "policy,waiting_time_s,time_loss_s\nA,-1,2",
        "bad.csv",
      ),
    ).toThrow(/non-negative number/);
    expect(() =>
      parseComparisonCsv(
        'policy,waiting_time_s,time_loss_s\n"A,1,2',
        "bad.csv",
      ),
    ).toThrow(/unterminated quoted/);
  });

  it("rejects CSVs without data rows", () => {
    expect(() =>
      parseComparisonCsv(
        "policy,waiting_time_s,time_loss_s\n",
        "empty.csv",
      ),
    ).toThrow(/no result rows/);
  });

  it("calculates sample mean and standard deviation by scenario, policy, and seed", () => {
    const rows = parseComparisonCsv(
      "policy,scenario,seed,waiting_time_s,time_loss_s\n" +
        "VYRO,normal,1,10,20\n" +
        "VYRO,normal,2,14,24\n" +
        "VYRO,heavy,1,30,40\n" +
        "Webster,normal,1,18,28\n",
      "results/seeds.csv",
    );
    expect(summarizeByScenarioAndPolicy(rows)).toEqual([
      {
        policy: "VYRO",
        scenario: "heavy",
        seed_ids: [1],
        waiting_time_mean_s: 30,
        waiting_time_std_s: null,
        time_loss_mean_s: 40,
        time_loss_std_s: null,
      },
      {
        policy: "VYRO",
        scenario: "normal",
        seed_ids: [1, 2],
        waiting_time_mean_s: 12,
        waiting_time_std_s: Math.sqrt(8),
        time_loss_mean_s: 22,
        time_loss_std_s: Math.sqrt(8),
      },
      {
        policy: "Webster",
        scenario: "normal",
        seed_ids: [1],
        waiting_time_mean_s: 18,
        waiting_time_std_s: null,
        time_loss_mean_s: 28,
        time_loss_std_s: null,
      },
    ]);
  });

  it("identifies duplicate seed records instead of double-counting them", () => {
    const rows = parseComparisonCsv(
      "policy,scenario,seed,waiting_time_s,time_loss_s\n" +
        "VYRO,normal,1,10,20\n" +
        "VYRO,normal,1,12,22\n",
      "duplicate.csv",
    );
    expect(findDuplicateSeedSamples(rows)).toEqual([
      "normal / VYRO / seed 1",
    ]);
  });
});
