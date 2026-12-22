export type Place = { code: string; city: string; country: string | null };
export type Valuation = {
  cash_brl: number | null; cash_exact_date: boolean; cash_source: string | null; value_per_k: number | null;
  opportunity_per_k: number | null; effective_brl: number | null; savings_brl: number | null; savings_pct: number | null;
  acquisition_brl: number | null; verdict: "miles" | "cash" | "even" | "insufficient"; missing: string[] | null;
  transfer: { from: string; bonus_pct: number; points: number; cost_brl: number | null; valid_until: string | null; warning: string } | null;
};
export type Offer = {
  id: number | null; key: string; kind: "cash" | "award"; source: string; source_label: string; status: string; status_label: string;
  confirmed: boolean; origin: Place; destination: Place; trip_type: "oneway" | "round"; national: boolean; priority: boolean;
  depart_date: string; return_date: string | null; cabin: string; airlines: { code: string; name: string }[];
  program: string | null; program_name: string | null; price: number | null; currency: string | null; price_brl: number | null;
  total_brl: number | null; miles: number | null; total_miles: number | null; taxes_brl: number | null; total_taxes_brl: number | null;
  duration_min: number | null; stops: number | null; seats: number | null; baggage: string | null; link: string | null;
  program_url: string | null; verify_link: string; partner_programs: string[]; source_ref: string | null; passengers: number;
  observed_at: string | null; fetched_at: string; age_hours: number;
  reference?: { value: number; basis: string; text: string } | null; reference_pct?: number | null; valuation?: Valuation | null;
  cost_brl?: number | null; savings_pct?: number | null; positioning_brl?: number | null;
  score?: { total: number; completeness: number; components: { key: string; label: string; value: number | null; weight: number }[] };
};
export type Coverage = { source: string; label: string; status: string; count: number; notes: string[]; checked_at: string };
export type Rankings = { cash: Offer[]; miles: Offer[]; overall: Offer[] };
export type Program = {
  code: string; name: string; alliance: string | null; url: string; bank: boolean; partners: string[]; automatic: boolean;
  opportunity_brl: number | null; acquisition_brl: number | null; reference: string | null; updated_at: string | null;
};
