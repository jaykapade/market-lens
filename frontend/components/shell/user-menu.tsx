import { currentUser, signIn, signOut } from "@/auth";
import { Button } from "@/components/ui/button";

import { UserDropdown } from "./user-dropdown";

export function SignInButton({
  label = "Sign in with Google",
  variant = "outline",
}: {
  label?: string;
  variant?: "outline" | "default";
}) {
  return (
    <form
      action={async () => {
        "use server";
        await signIn("google");
      }}
    >
      <Button type="submit" variant={variant}>
        {label}
      </Button>
    </form>
  );
}

/** Header sign-in / account menu. Reads the session, so render it inside Suspense. */
export async function UserMenu() {
  const user = await currentUser();
  if (!user) return <SignInButton label="Sign in" />;

  return (
    <UserDropdown
      email={user.email ?? null}
      name={user.name ?? null}
      image={user.image ?? null}
      signOutAction={async () => {
        "use server";
        await signOut();
      }}
    />
  );
}
