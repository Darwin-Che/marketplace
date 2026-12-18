/**
 * Browser-side calls to the sign-in API. Requests go to /api through Caddy,
 * so the httpOnly session cookie is sent and stored automatically.
 */

export type CurrentUser = {
  id: string;
  username: string;
  email: string;
  name: string;
  avatar_url: string | null;
  status: "active" | "banned";
  edu_verified: boolean;
  created_at: string;
};

export type AuthConfig = {
  google_client_id: string | null;
  dev_login_enabled: boolean;
  seed_login_enabled: boolean;
};

type SignInResponse = {
  user: CurrentUser;
  is_new_user: boolean;
};

export class AuthRequestError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "AuthRequestError";
    this.status = status;
  }
}

async function request(
  path: string,
  init: { method?: "GET" | "POST"; body?: string } = {},
) {
  return fetch(`/api${path}`, {
    method: init.method ?? "GET",
    body: init.body,
    credentials: "same-origin",
    cache: "no-store",
    headers: { "Content-Type": "application/json" },
  });
}

async function failure(response: Response): Promise<AuthRequestError> {
  let message = `Request failed with HTTP ${response.status}.`;
  try {
    const body = await response.json();
    if (typeof body?.detail === "string") message = body.detail;
  } catch {
    // Keep the generic message when the body is not JSON.
  }
  return new AuthRequestError(message, response.status);
}

/** Returns the signed-in user, or null for guests. */
export async function fetchCurrentUser(): Promise<CurrentUser | null> {
  const response = await request("/users/me");
  if (response.status === 401 || response.status === 403) return null;
  if (!response.ok) throw await failure(response);
  return (await response.json()) as CurrentUser;
}

export async function fetchAuthConfig(): Promise<AuthConfig> {
  const response = await request("/auth/config");
  if (!response.ok) throw await failure(response);
  return (await response.json()) as AuthConfig;
}

export async function signInWithGoogle(
  idToken: string,
): Promise<SignInResponse> {
  const response = await request("/auth/google", {
    method: "POST",
    body: JSON.stringify({ id_token: idToken }),
  });
  if (!response.ok) throw await failure(response);
  return (await response.json()) as SignInResponse;
}

/** Local development only; the backend answers 404 when it is turned off. */
export async function signInForDevelopment(
  email: string,
  name: string,
): Promise<SignInResponse> {
  const response = await request("/auth/dev-login", {
    method: "POST",
    body: JSON.stringify({ email, name: name.trim() || null }),
  });
  if (!response.ok) throw await failure(response);
  return (await response.json()) as SignInResponse;
}

export async function signInAsSeedUser(
  username: string,
  passcode: string,
): Promise<SignInResponse> {
  const response = await request("/auth/seed-login", {
    method: "POST",
    body: JSON.stringify({ username, passcode }),
  });
  if (!response.ok) throw await failure(response);
  return (await response.json()) as SignInResponse;
}

export async function signOut(): Promise<void> {
  const response = await request("/auth/logout", { method: "POST" });
  if (!response.ok) throw await failure(response);
}
