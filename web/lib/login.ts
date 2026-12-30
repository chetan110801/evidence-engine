// Who is here? Google's Firebase knows it: it checks passwords, sends the mails, and gives out a token
// that says for one hour who somebody is. Our API checks this token, and never sees a password.
//
// Firebase's code is large. So only the pages that need it load it, and no other file knows it.

import type { Auth, User } from "firebase/auth";

// Neither is a secret: every visitor's browser gets them. They only say which project is meant.
const PROJECT = process.env.NEXT_PUBLIC_FIREBASE_PROJECT ?? "demo-evidence-engine";
const KEY = process.env.NEXT_PUBLIC_FIREBASE_KEY ?? "laptop";

/** Without a project at Firebase there are no accounts, and the app answers from papers only. */
export const ACCOUNTS = PROJECT !== "";

/** Google's own stand-in, in a container on this laptop. It sends no mails: the lab shows them. */
export const LAPTOP = PROJECT.startsWith("demo-");

export type Person = {
  mail: string;
  /** They have opened a link in a mail to this address, or came with Google's login. */
  confirmed: boolean;
  /** They log in with a password, and not with Google. */
  password: boolean;
};

type Firebase = { sdk: typeof import("firebase/auth"); auth: Auth };
let begun: Promise<Firebase> | undefined;

/** The first call decides about `google`. Only a page with a button for Google's login needs Google's
 *  script for it, and has to have it early: a browser opens a new window only right after a click. */
function firebase(google = false): Promise<Firebase> {
  begun ??= begin(google).catch((error) => {
    begun = undefined; // the next one tries again
    throw error;
  });
  return begun;
}

async function begin(google: boolean): Promise<Firebase> {
  const [{ initializeApp }, sdk] = await Promise.all([import("firebase/app"), import("firebase/auth")]);
  const app = initializeApp({ projectId: PROJECT, apiKey: KEY, authDomain: `${PROJECT}.firebaseapp.com` });
  const auth = sdk.initializeAuth(app, {
    persistence: [sdk.indexedDBLocalPersistence, sdk.browserLocalPersistence],
    popupRedirectResolver: google ? sdk.browserPopupRedirectResolver : undefined,
  });
  if (LAPTOP) sdk.connectAuthEmulator(auth, "http://127.0.0.1:9099", { disableWarnings: true });
  return { sdk, auth };
}

/** Behind the link of a mail stands a page of Google's. From there, a button leads back to us. */
const back = () => ({ url: `${location.origin}/home/` });

const about = (user: User): Person => ({
  mail: user.email ?? "",
  confirmed: user.emailVerified,
  password: user.providerData.some(({ providerId }) => providerId === "password"),
});

/** Calls `tell` with whoever is logged in: now, and after every change, also one in another tab. */
export function watch(
  tell: (person: Person | null) => void,
  failed: (reason: string) => void,
  google = false,
): () => void {
  let over = false;
  let end: (() => void) | undefined;
  firebase(google).then(
    ({ sdk, auth }) => {
      if (!over) end = sdk.onIdTokenChanged(auth, (user) => tell(user && about(user)));
    },
    (error) => over || failed(reasonOf(error)),
  );
  return () => {
    over = true;
    end?.();
  };
}

export async function signUp(mail: string, password: string): Promise<void> {
  const { sdk, auth } = await firebase();
  const { user } = await sdk.createUserWithEmailAndPassword(auth, mail, password);
  // The account is there, also if this mail gets lost. The settings can send it again.
  await sdk.sendEmailVerification(user, back()).catch(() => undefined);
}

export async function logIn(mail: string, password: string): Promise<void> {
  const { sdk, auth } = await firebase();
  await sdk.signInWithEmailAndPassword(auth, mail, password);
}

/** Returns true if this person is here for the first time. */
export async function withGoogle(): Promise<boolean> {
  const { sdk, auth } = await firebase(true);
  const came = await sdk.signInWithPopup(auth, new sdk.GoogleAuthProvider());
  return sdk.getAdditionalUserInfo(came)?.isNewUser ?? false;
}

/** A link with which they choose a new password. For an address without an account, nothing is said:
 *  who asks doesn't learn which addresses have one, whatever the setting for it at Google says. */
export async function sendNewPassword(mail: string): Promise<void> {
  const { sdk, auth } = await firebase();
  await sdk.sendPasswordResetEmail(auth, mail, back()).catch((error) => {
    if (reasonOf(error) !== "user-not-found") throw error;
  });
}

/** Once more the link that proves that the address is theirs. */
export async function sendProof(): Promise<void> {
  const { sdk, auth } = await firebase();
  if (auth.currentUser) await sdk.sendEmailVerification(auth.currentUser, back());
}

/** They may have opened that link in the meantime, in another tab or on their phone. Our API believes
 *  only the token, so that is what is looked at: without a new one, it would say "not confirmed" for
 *  up to an hour. */
export async function lookAgain(): Promise<void> {
  const { auth } = await firebase();
  const user = auth.currentUser;
  if (!user || (await user.getIdTokenResult()).claims.email_verified) return;
  await user.reload();
  if (user.emailVerified) await user.getIdToken(true);
}

export async function logOut(): Promise<void> {
  const { auth } = await firebase();
  await auth.signOut();
}

/** What our API wants to see. Firebase renews it by itself. `fresh`: also before its hour is over. */
export async function token(fresh = false): Promise<string> {
  const { auth } = await firebase();
  await auth.authStateReady();
  return (await auth.currentUser?.getIdToken(fresh)) ?? "";
}

/** What went wrong, in one word. lib/texts.ts has the sentence for it. */
export function reasonOf(error: unknown): string {
  const code = error instanceof Error && "code" in error ? String(error.code) : "";
  if (code.startsWith("auth/")) return code.slice("auth/".length);
  return "offline"; // Firebase's own code didn't come
}
