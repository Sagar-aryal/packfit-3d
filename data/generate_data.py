import csv
import random
from pathlib import Path

DATA_DIR = Path(__file__).parent

BOX_CATALOG = [
    ("BOX-XS", "XS Mailer", 18, 12, 8, 2.0),
    ("BOX-S", "Small Carton", 24, 16, 12, 4.0),
    ("BOX-SM", "Small-Medium", 30, 22, 16, 7.0),
    ("BOX-M", "Medium Standard", 36, 26, 20, 10.0),
    ("BOX-ML", "Medium-Large", 42, 32, 24, 14.0),
    ("BOX-L", "Large Carton", 50, 38, 30, 18.0),
    ("BOX-XL", "XL Shipping Box", 58, 44, 36, 24.0),
    ("BOX-XXL", "XXL Freight Box", 66, 52, 44, 30.0),
]

PRODUCT_POOL = [
    ("Wireless Headphones", 19, 16, 8, 0.45, True),
    ("Hardcover Tech Book", 23, 16, 3, 0.85, False),
    ("Ceramic Coffee Mug", 12, 10, 11, 0.40, True),
    ("Cotton Hoodie", 28, 22, 6, 0.65, False),
    ("Glass Olive Oil Bottle", 8, 8, 26, 0.95, True),
    ("Mechanical Keyboard", 34, 14, 4, 1.10, True),
    ("Stainless Water Bottle", 9, 9, 25, 0.50, False),
    ("Board Game Box", 30, 30, 7, 1.35, False),
    ("Skincare Serum Set", 15, 11, 6, 0.35, True),
    ("Running Shoes Box", 33, 21, 13, 1.20, False),
    ("Desk LED Lamp", 26, 15, 14, 0.90, True),
    ("USB-C Hub & Cables", 14, 9, 4, 0.25, False),
]


def generate_all(num_orders: int = 200, seed: int = 42) -> None:
    rng = random.Random(seed)

    boxes_path = DATA_DIR / "default_boxes.csv"
    with boxes_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["box_id", "name", "length", "width", "height", "max_weight"])
        writer.writerows(BOX_CATALOG)

    orders_path = DATA_DIR / "sample_orders.csv"
    with orders_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["order_id", "item_id", "name", "length", "width", "height", "weight", "fragile"])
        item_counter = 1
        for i in range(1, num_orders + 1):
            order_id = f"ORD-{1000 + i}"
            # Realistic distribution: mix of 1-item and multi-item (2-5) orders
            count = rng.choices([1, 2, 3, 4, 5], weights=[25, 35, 22, 12, 6])[0]
            chosen = rng.choices(PRODUCT_POOL, k=count)
            for name, l, w, h, wt, fragile in chosen:
                writer.writerow([order_id, f"ITM-{item_counter:04d}", name, l, w, h, wt, fragile])
                item_counter += 1

    print(f"Generated {len(BOX_CATALOG)} boxes -> {boxes_path}")
    print(f"Generated {num_orders} orders ({item_counter - 1} items) -> {orders_path}")


if __name__ == "__main__":
    generate_all()