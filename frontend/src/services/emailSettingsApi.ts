import api from "./api";
import type { EmailSettings, EmailSettingsRequest, EmailTestResult } from "../types/emailSettings";

const BASE = "/settings/email";

export const emailSettingsApi = {
  async read(signal?: AbortSignal): Promise<EmailSettings> {
    return (await api.get<EmailSettings>(BASE, { signal })).data;
  },
  async save(request: EmailSettingsRequest): Promise<EmailSettings> {
    return (await api.put<EmailSettings>(BASE, request)).data;
  },
  async sendTest(to: string): Promise<EmailTestResult> {
    return (await api.post<EmailTestResult>(`${BASE}/test`, { to })).data;
  },
};
