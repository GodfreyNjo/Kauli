"""What the sign-in page says when a password sign-in fails, in words that tell the person what to do next.

The live data: 31 of 276 sign-in attempts failed with "Invalid login credentials", and 5 stopped at
"Email not confirmed" with no way forward on the page. Ten of fourteen customers joined with Google, so a
wrong-password message is often really "you joined with Google". Each message points at the way in that works:
Google, a one-time email link (no password, and it confirms the address too), or resetting the password.
"""
from __future__ import annotations

NOT_CONFIRMED = ("You have not confirmed your email yet. Open the message we sent you and press the link in it, "
                 "or press \"Email me a sign-in link instead\" below and you are in without a password.")
WRONG = ("That email and password do not match. If you joined with Google, press \"Continue with Google\". "
         "Otherwise reset your password with the link below, or press \"Email me a sign-in link instead\".")
CREATED = ("Account created for {email}. Check your email and press the link to confirm it, then sign in. "
           "No email yet? Press \"Email me a sign-in link instead\" on the sign-in page and you are in "
           "without a password.")


def friendly(error: str | None) -> str:
    """The message for a failed password sign-in. Anything we do not recognise is shown as it is."""
    low = (error or "").lower()
    if "not confirmed" in low:
        return NOT_CONFIRMED
    if not low or "invalid login" in low or "invalid credentials" in low:
        return WRONG
    return error or WRONG
