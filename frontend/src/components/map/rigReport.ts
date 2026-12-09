import { capture } from "../../lib/analytics";

export type RigReportStatus = "rigSaved" | "rigLimited" | "rigRetry";

export async function submitRigReport(latitude: number, longitude: number): Promise<RigReportStatus> {
  capture("rig_report_clicked");
  try {
    const response = await fetch("/rig-reports", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ latitude, longitude }),
    });
    if (response.status === 429) return "rigLimited";
    return response.ok ? "rigSaved" : "rigRetry";
  } catch {
    return "rigRetry";
  }
}
