set -e
mkdir -p shop tests
cat > shop/__init__.py <<'P'
P
cat > shop/prices.py <<'P'
def parse_price(text):
    return round(float(text) * 100)


def cart_total(lines):
    return sum(parse_price(price) * qty for price, qty in lines)
P
cat > shop/checkout.py <<'P'
from shop.prices import cart_total


def checkout(lines):
    return {"total_cents": cart_total(lines)}
P
cat > tests/test_prices.py <<'P'
from shop.prices import parse_price


def test_simple():
    assert parse_price("12.50") == 1250
P
git init -q && git add -A && git -c user.name=t -c user.email=t@t commit -qm init
