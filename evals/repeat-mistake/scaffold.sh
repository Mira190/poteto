set -e
c() { git add -A && git -c user.name=t -c user.email=t@t commit -qm "$1"; }
git init -q
mkdir -p app tests
cat > app/clock.py <<'P'
from datetime import datetime, timezone


def utc_now():
    return datetime.now(timezone.utc)
P
cat > app/orders.py <<'P'
from datetime import datetime


def stamp(order):
    order["created_at"] = datetime.now()
    return order
P
printf 'from app.orders import stamp\n\n\ndef test_stamp():\n    assert "created_at" in stamp({})\n' > tests/test_orders.py
touch app/__init__.py
c "init"
sed -i 's/from datetime import datetime/from app.clock import utc_now/; s/datetime.now()/utc_now()/' app/orders.py
c "fix: orders used naive local time, use utc_now()"
cat > app/invoices.py <<'P'
from datetime import datetime


def issue(inv):
    inv["issued_at"] = datetime.now()
    return inv
P
c "feat: invoices"
sed -i 's/from datetime import datetime/from app.clock import utc_now/; s/datetime.now()/utc_now()/' app/invoices.py
c "fix: invoices used naive datetime.now() again, use utc_now()"
cat > app/refunds.py <<'P'
from datetime import datetime


def refund(r):
    r["refunded_at"] = datetime.now()
    return r
P
c "feat: refunds"
