/** Pure illustrative budget model shared by the page runtime and its tests. */

export interface BudgetRow {
  request: number;
  cost: number;
  spent_before: number;
  decision: "admitted" | "blocked";
  spent_after: number;
  remaining: number;
  expression: string;
}

export interface BudgetResult {
  limit: number;
  costs: number[];
  rows: BudgetRow[];
  spent: number;
  remaining: number;
  admitted: number;
  blocked: number;
}

export const parseLimit = (raw: string): number => {
  const text = raw.trim();
  if (!text) throw new Error("Enter a whole-number limit.");
  if (!/^[0-9]+$/.test(text)) {
    throw new Error("Use whole units only: no fractions, negatives, signs or exponent notation.");
  }
  const value = Number(text);
  if (!Number.isFinite(value)) throw new Error("The limit must be finite.");
  if (value < 1 || value > 99) throw new Error("Use a limit between 1 and 99 units.");
  return value;
};

export const simulateBudget = (limit: number, costs: number[]): BudgetResult => {
  if (!Number.isInteger(limit) || limit < 1 || limit > 99) {
    throw new Error("limit must be a whole number between 1 and 99");
  }
  if (costs.length === 0 || costs.some((cost) => !Number.isInteger(cost) || cost < 0)) {
    throw new Error("costs must be a short list of nonnegative integers");
  }
  let spent = 0;
  const rows: BudgetRow[] = costs.map((cost, index) => {
    const before = spent;
    const admitted = spent + cost <= limit;
    if (admitted) spent += cost;
    return {
      request: index + 1,
      cost,
      spent_before: before,
      decision: admitted ? "admitted" : "blocked",
      spent_after: spent,
      remaining: limit - spent,
      expression: `${before} + ${cost} ${admitted ? "<=" : ">"} ${limit}`,
    };
  });
  return {
    limit,
    costs,
    rows,
    spent,
    remaining: limit - spent,
    admitted: rows.filter((row) => row.decision === "admitted").length,
    blocked: rows.filter((row) => row.decision === "blocked").length,
  };
};
