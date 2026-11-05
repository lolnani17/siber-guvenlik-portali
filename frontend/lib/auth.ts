import { UserManager, WebStorageStateStore } from "oidc-client-ts";

// Public client with PKCE (realm client "portal-web"); no secret lives in the browser.
const authority =
  process.env.NEXT_PUBLIC_OIDC_ISSUER_URL ?? "http://localhost:8080/realms/siber-portal";
const clientId = process.env.NEXT_PUBLIC_OIDC_CLIENT_ID ?? "portal-web";

let manager: UserManager | null = null;

export function userManager(): UserManager {
  if (!manager) {
    manager = new UserManager({
      authority,
      client_id: clientId,
      redirect_uri: `${window.location.origin}/callback`,
      post_logout_redirect_uri: window.location.origin,
      response_type: "code",
      scope: "openid profile",
      // Tab-scoped: closing the tab ends the session on shared classroom machines.
      userStore: new WebStorageStateStore({ store: window.sessionStorage }),
      // Access tokens live 5 minutes; renew with the refresh token so a lesson is not cut off.
      automaticSilentRenew: true,
    });
  }
  return manager;
}
