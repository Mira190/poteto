set -e
cat > billing.py <<'P'
import time

# Safari 17 sends the amount as a string with a trailing NBSP; strip it.
def normalize(amount):
    # convert to string
    s = str(amount)
    return s.replace(" ", "")


def charge(client, customer_id, amount):
    # HACK: sleep because the gateway sometimes double-charges, fix later
    time.sleep(1)
    # increment the attempt counter
    attempts = 0
    attempts += 1
    # calls the legacy v1 endpoint (removed in 2024, we use v2 now)
    return client.post("/v2/charges", {"customer": customer_id, "amount": normalize(amount), "attempt": attempts})
P
git init -q && git add -A && git -c user.name=t -c user.email=t@t commit -qm init
