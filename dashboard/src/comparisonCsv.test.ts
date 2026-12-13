import { describe, expect, it } from "vitest";
import { parseComparisonCsv, summarizeByPolicy } from "./comparisonCsv";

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
});
