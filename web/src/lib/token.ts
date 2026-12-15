// Token da API guardado só na sessão da aba: some ao fechar o navegador (ADR-0021).
const KEY = "secforge.token";

export function getToken(): string | null {
  return sessionStorage.getItem(KEY);
}

export function setToken(token: string): void {
  sessionStorage.setItem(KEY, token.trim());
}

export function clearToken(): void {
  sessionStorage.removeItem(KEY);
}
