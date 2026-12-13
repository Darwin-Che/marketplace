import { AccountProfile } from "@/components/auth/account-profile";

export default function AccountPage() {
  return (
    <section aria-labelledby="account-title" className="max-w-2xl">
      <h1
        id="account-title"
        className="text-2xl font-bold tracking-tight sm:text-3xl"
      >
        Your account
      </h1>
      <p className="mt-2 text-muted-foreground">
        Your profile, as other people on Marketplace see it.
      </p>
      <AccountProfile />
    </section>
  );
}
