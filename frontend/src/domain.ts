import type { components } from "./api";
export type T = components["schemas"];
export type Snap = T["Incident"];
export type Case = {
  id: string;
  title: string;
  ambiguity: string;
  environment: string;
  difficulty: string;
  region: string;
  language: string;
  source: string;
  fleet: string[];
  district: string;
  outline: Point[][];
};
export type Catalog = {
  items: Case[];
  packs: Record<string, Record<string, string>>;
};
export type Ref = { id: string; token: string; scenario: string };
export type Send = (
  kind: T["Command"]["kind"],
  props?: Partial<T["Command"]>,
) => Promise<void>;
export type Point = [number, number];
export type RecordLine = {
  revision: number;
  elapsed: number;
  message: string;
  kind: string;
  phase: string;
  p: number[] | null;
  approval: string | null;
};
export const labels = { en: "English", hi: "हिन्दी", kn: "ಕನ್ನಡ", or: "ଓଡ଼ିଆ" };
export const colors = ["#59b8ff", "#ffb958", "#c194ff", "#f88bb4"];
export const stamp = (s: number) =>
  String(Math.floor(s / 60)).padStart(2, "0") +
  ":" +
  String(Math.floor(s % 60)).padStart(2, "0");
export const time = (s?: number | null) =>
  s == null
    ? "Unreachable"
    : s >= 60
      ? Math.floor(Math.round(s) / 60) + "m " + (Math.round(s) % 60) + "s"
      : Math.round(s) + "s";
export const pct = (n: number) => Math.round(n * 100) + "%";
export function riskSummary(best: T["Action"]) {
  const outcomes = Object.values(best.outcomes);
  if (outcomes.some((x) => x.seconds == null)) {
    return "Wrong approach · unreachable recovery";
  }
  const worst = Math.max(
    0,
    ...outcomes.map((x) => (x.seconds as number) - best.seconds),
  );
  return "Wrong approach · up to +" + time(worst);
}
export class RequestError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export function describeError(e: unknown) {
  return e instanceof Error ? e.message : "Could not complete the request.";
}
export async function api<A>(
  url: string,
  token?: string,
  body?: object,
  retries = 2,
): Promise<A> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (token) headers.Authorization = token;
  try {
    const res = await fetch("/api/v1/" + url, {
      headers,
      method: body ? "POST" : "GET",
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(url === "corridor" ? 45000 : 8000),
    });
    if (!res.ok) {
      const detail = (await res.json().catch(() => ({}))).detail;
      throw new RequestError(
        res.status,
        typeof detail === "string"
          ? detail
          : "Request rejected • " + res.status,
      );
    }
    return await res.json();
  } catch (e) {
    if (e instanceof RequestError && e.status < 500) throw e;
    if (!body && retries > 0) {
      await new Promise((r) => setTimeout(r, 250 + Math.random() * 300));
      return api<A>(url, token, undefined, retries - 1);
    }
    if (
      e instanceof TypeError ||
      (e instanceof DOMException && e.name === "TimeoutError")
    ) {
      throw new RequestError(
        0,
        "Cannot reach the local simulator. Check the server and try again.",
      );
    }
    throw e;
  }
}
export function newer(old: Snap | undefined, s: Snap) {
  if (s.v !== 1) throw Error("Incompatible server");
  return !old || old.id !== s.id || s.revision >= old.revision ? s : old;
}
export function shouldPauseAutoplay(snap: Snap) {
  return (
    snap.stale ||
    ["complete", "escalated", "hold", "discovered"].includes(snap.phase)
  );
}
